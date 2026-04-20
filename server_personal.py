#!/usr/bin/env python3
"""IB Dashboard Personal - Flask backend for single-user local deployment."""

import json
import os
import sys
import time
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from flask import Flask, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
from functools import wraps
import redis
from rq import Queue
import jwt

from utils.env_bootstrap import load_project_env

load_project_env()

# ------------------------------------------------------------------
# Auth Config
# ------------------------------------------------------------------
import secrets
_jwt_secret = os.environ.get("JWT_SECRET", "")
if not _jwt_secret:
    _jwt_secret = secrets.token_urlsafe(32)
    print("⚠️  WARNING: JWT_SECRET not set. Using a random key (tokens will not survive restart).")
_AUTH_CONFIG = {
    "jwt_secret": _jwt_secret,
    "jwt_expiry_hours": 168,  # 7 days
}

def _require_auth(fn):
    @wraps(fn)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return jsonify({"error": "Unauthorized"}), 401
        token = auth_header[7:]
        try:
            jwt.decode(token, _AUTH_CONFIG["jwt_secret"], algorithms=["HS256"])
        except Exception:
            return jsonify({"error": "Invalid or expired token"}), 401
        return fn(*args, **kwargs)
    return decorated

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from db.postgres_client import get_cursor, execute, execute_one
from workers.jobs_personal import import_xml_job, flex_sync_job, set_flex_credentials
from utils.crypto_token import encrypt_token, decrypt_token
from workers.alerting import run_alerts

# ------------------------------------------------------------------
# Config
# ------------------------------------------------------------------
APP_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(APP_DIR, "uploads")
BACKUP_DIR = os.path.join(APP_DIR, "backups")
DATA_DIR = os.path.join(APP_DIR, "data")
CONFIG_DIR = os.path.join(APP_DIR, "config")

_USERS_FILE = os.path.join(CONFIG_DIR, "users.json")

def _load_users():
    if os.path.exists(_USERS_FILE):
        with open(_USERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def _save_users(users):
    with open(_USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=2, ensure_ascii=False)
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "200"))
def _safe_float(v):
    try:
        return float(v) if v is not None else 0.0
    except Exception:
        return 0.0


def _get_personal_user_id():
    # 1. 优先从数据库读取
    try:
        rows = execute("SELECT DISTINCT user_id FROM daily_nav LIMIT 2")
        if len(rows) == 1:
            return str(rows[0]["user_id"])
    except Exception:
        pass
    # 2. 从现有的 dashboard json 文件名推断 user_id
    try:
        import glob, re
        pattern = os.path.join(DATA_DIR, "dashboard_*_*.json")
        for f in glob.glob(pattern):
            basename = os.path.basename(f)
            m = re.match(r"dashboard_.+_(.+)\.json", basename)
            if m:
                uid = m.group(1)
                if uid and uid not in ("demo", "personal", "0") and os.path.getsize(f) > 1000:
                    return uid
    except Exception:
        pass
    return "personal"

PERSONAL_USER_ID = _get_personal_user_id()

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(CONFIG_DIR, exist_ok=True)

# Redis / RQ (optional, used for async flex sync)
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
redis_conn = redis.from_url(REDIS_URL)
queue = Queue(connection=redis_conn)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

_CORS_ORIGIN = os.environ.get("CORS_ORIGIN", "*")

IB_PROXY = os.environ.get("IB_PROXY", "")
IB_PROXIES = {"http": IB_PROXY, "https": IB_PROXY} if IB_PROXY else None


@app.after_request
def add_security_headers(response):
    response.headers["Access-Control-Allow-Origin"] = _CORS_ORIGIN
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.route("/<path:path>", methods=["OPTIONS"])
def cors_preflight(path):
    return jsonify({"ok": True}), 200


# ------------------------------------------------------------------
# Auth API
# ------------------------------------------------------------------
@app.route("/api/auth/register", methods=["POST"])
def api_register():
    data = request.get_json(force=True) or {}
    username = (data.get("username") or "").strip()
    password = (data.get("password") or "").strip()
    if not username or not password:
        return jsonify({"error": "用户名和密码不能为空"}), 400
    if len(password) < 6:
        return jsonify({"error": "密码至少 6 位"}), 400
    users = _load_users()
    if username in users:
        return jsonify({"error": "用户名已存在"}), 409
    from werkzeug.security import generate_password_hash
    users[username] = {"password_hash": generate_password_hash(password)}
    _save_users(users)
    return jsonify({"success": True, "message": "注册成功"})


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json(force=True) or {}
    username = (data.get("username") or "").strip()
    password = (data.get("password") or "").strip()
    users = _load_users()
    user = users.get(username)
    if not user:
        return jsonify({"error": "用户名或密码错误"}), 401
    from werkzeug.security import check_password_hash
    if not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "用户名或密码错误"}), 401
    token = jwt.encode(
        {
            "sub": username,
            "iat": datetime.utcnow(),
            "exp": datetime.utcnow() + timedelta(hours=_AUTH_CONFIG["jwt_expiry_hours"]),
        },
        _AUTH_CONFIG["jwt_secret"],
        algorithm="HS256",
    )
    return jsonify({"success": True, "token": token, "username": username})


@app.route("/api/auth/me", methods=["GET"])
def api_me():
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return jsonify({"authenticated": False}), 200
    token = auth_header[7:]
    try:
        payload = jwt.decode(token, _AUTH_CONFIG["jwt_secret"], algorithms=["HS256"])
        return jsonify({"authenticated": True, "username": payload.get("sub")})
    except Exception:
        return jsonify({"authenticated": False}), 200


# ------------------------------------------------------------------
# Personal settings (FlexQuery token + query_id)
# ------------------------------------------------------------------
SETTINGS_FILE = os.path.join(CONFIG_DIR, "personal_settings.json")


def _load_settings():
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"token": "", "query_id": "", "auto_sync": False, "sync_interval_minutes": 30}


def _reschedule_flex_sync(scheduler):
    settings = _load_settings()
    minutes = settings.get("sync_interval_minutes", 30)
    auto_sync = settings.get("auto_sync", False)
    job_id = "flex_sync_job"
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)
    if auto_sync and minutes > 0:
        scheduler.add_job(
            _run_scheduled_flex_sync,
            "interval",
            minutes=minutes,
            id=job_id,
            replace_existing=True
        )
        print(f"🔄 FlexQuery auto-sync scheduled every {minutes} min")


def _run_scheduled_flex_sync():
    settings = _load_settings()
    token = settings.get("token", "").strip()
    query_id = settings.get("query_id", "").strip()
    if not token or not query_id:
        return
    set_flex_credentials(token, query_id)
    try:
        result = flex_sync_job(PERSONAL_USER_ID)
        if result.get("status") == "done":
            _regenerate_all_dashboards()
    except Exception as e:
        print(f"Scheduled flex sync failed: {e}")


def _save_settings(data):
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


@app.route("/api/settings", methods=["GET"])
def api_settings_get():
    settings = _load_settings()
    return jsonify(settings)


@app.route("/api/settings", methods=["POST"])
@_require_auth
def api_settings_post():
    data = request.get_json(force=True) or {}
    settings = _load_settings()
    if "token" in data:
        settings["token"] = data["token"]
    if "query_id" in data:
        settings["query_id"] = data["query_id"]
    if "auto_sync" in data:
        settings["auto_sync"] = bool(data["auto_sync"])
    if "sync_interval_minutes" in data:
        settings["sync_interval_minutes"] = int(data["sync_interval_minutes"])
    _save_settings(settings)
    # Reschedule if scheduler is available globally
    try:
        _reschedule_flex_sync(globals().get("_scheduler"))
    except Exception:
        pass
    return jsonify({"success": True, "settings": settings})


# ------------------------------------------------------------------
# Accounts
# ------------------------------------------------------------------
ACCOUNTS_CONFIG = os.path.join(DATA_DIR, "accounts_config.json")


def _load_accounts():
    if os.path.exists(ACCOUNTS_CONFIG):
        with open(ACCOUNTS_CONFIG, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        # Normalize old format (id/name) to new format (alias/label)
        accounts = cfg.get("accounts", [])
        normalized = []
        for a in accounts:
            normalized.append({
                "alias": a.get("alias") or a.get("id") or a.get("accountId") or "combined",
                "label": a.get("label") or a.get("name") or a.get("alias") or a.get("id") or "组合账户",
                "color": a.get("color", "#3b82f6"),
                "isDefault": a.get("isDefault", False)
            })
        cfg["accounts"] = normalized
        return cfg
    return {"accounts": []}


@app.route("/api/accounts")
def api_accounts():
    cfg = _load_accounts()
    accounts = cfg.get("accounts", [])
    if not accounts:
        # Fallback: derive from database
        rows = execute("SELECT DISTINCT account_id FROM daily_nav ORDER BY account_id")
        aliases = [r["account_id"] for r in rows]
        accounts = []
        for alias in aliases:
            accounts.append({
                "alias": alias,
                "label": alias,
                "color": "#3b82f6",
                "isDefault": len(accounts) == 0
            })
        if not aliases:
            accounts = [{"alias": "combined", "label": "组合账户", "color": "#3b82f6", "isDefault": True}]
        cfg["accounts"] = accounts
        with open(ACCOUNTS_CONFIG, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    return jsonify({"accounts": accounts})


@app.route("/api/positions")
def api_positions():
    """返回最新日期的持仓列表，供外部应用调用。"""
    try:
        # 取该用户最新有持仓的日期
        latest_date_row = execute_one(
            "SELECT MAX(date) as latest_date FROM positions WHERE user_id = %s",
            (PERSONAL_USER_ID,)
        )
        latest_date = latest_date_row["latest_date"] if latest_date_row else None
        if not latest_date:
            return jsonify({"positions": [], "asOfDate": None, "count": 0})

        # 读取移动加权 / 摊薄成本
        cb_rows = execute(
            "SELECT account_id, symbol, total_qty, total_cost_avg, total_cost_diluted FROM cost_basis_snapshots WHERE user_id = %s",
            (PERSONAL_USER_ID,)
        )
        cost_basis_map = {}
        for cb in cb_rows:
            key = (cb["account_id"], cb["symbol"])
            qty = _safe_float(cb["total_qty"])
            avg_cost = _safe_float(cb["total_cost_avg"])
            diluted_cost = _safe_float(cb["total_cost_diluted"])
            cost_basis_map[key] = {
                "avgCostBasisPrice": round(avg_cost / qty, 6) if qty > 0 else 0,
                "avgCostBasisMoney": round(avg_cost, 2),
                "dilutedCostBasisPrice": round(diluted_cost / qty, 6) if qty > 0 else 0,
                "dilutedCostBasisMoney": round(diluted_cost, 2),
            }

        rows = execute(
            """
            SELECT
                account_id,
                date,
                symbol,
                description,
                asset_type,
                mark_price,
                position_value,
                position_value_in_base,
                mark_price_in_base,
                quantity,
                currency,
                cost_basis_price
            FROM positions
            WHERE user_id = %s AND date = %s
            ORDER BY account_id, position_value_in_base DESC NULLS LAST
            """,
            (PERSONAL_USER_ID, latest_date)
        )
        positions = []
        for r in rows:
            qty = float(r["quantity"]) if r["quantity"] is not None else None
            mark_price = float(r["mark_price"]) if r["mark_price"] is not None else None
            position_value = float(r["position_value"]) if r["position_value"] is not None else None
            # 若 XML 未提供 quantity，则尝试用 positionValue / markPrice 估算
            if qty is None and mark_price and position_value and mark_price > 0:
                qty = round(position_value / mark_price, 4)

            cost_basis = r["cost_basis_price"]
            if cost_basis is not None:
                cost_basis = float(cost_basis)
                # 过滤掉 IB 返回的 0 值（表示未配置成本价字段）
                if cost_basis == 0:
                    cost_basis = None

            cb = cost_basis_map.get((r["account_id"], r["symbol"]), {})
            positions.append({
                "accountId": r["account_id"],
                "date": r["date"].isoformat() if r["date"] else None,
                "symbol": r["symbol"],
                "description": r["description"],
                "assetType": r["asset_type"],
                "currency": r["currency"] or "USD",
                "quantity": qty,
                "costBasisPrice": cost_basis,
                "avgCostBasisPrice": cb.get("avgCostBasisPrice") or None,
                "avgCostBasisMoney": cb.get("avgCostBasisMoney") or None,
                "dilutedCostBasisPrice": cb.get("dilutedCostBasisPrice") or None,
                "dilutedCostBasisMoney": cb.get("dilutedCostBasisMoney") or None,
                "markPrice": mark_price,
                "positionValue": position_value,
                "positionValueInBase": float(r["position_value_in_base"]) if r["position_value_in_base"] is not None else None,
                "markPriceInBase": float(r["mark_price_in_base"]) if r["mark_price_in_base"] is not None else None,
            })
        return jsonify({
            "positions": positions,
            "asOfDate": latest_date.isoformat(),
            "count": len(positions)
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ------------------------------------------------------------------
# Upload
# ------------------------------------------------------------------
@app.route("/api/upload/xml", methods=["POST"])
@_require_auth
def api_upload_xml():
    if "file" not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "No selected file"}), 400
    filename = secure_filename(file.filename)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    save_name = f"upload_{ts}_{filename}"
    save_path = os.path.join(UPLOAD_DIR, save_name)
    file.save(save_path)

    # Run import synchronously for personal use (no RQ queue needed)
    try:
        result = import_xml_job(PERSONAL_USER_ID, save_path)
        if result.get("success"):
            # regenerate dashboards after successful import
            _regenerate_all_dashboards()
            return jsonify({"success": True, "message": "Import finished", "result": result})
        else:
            return jsonify({"success": False, "error": result.get("error", "Import failed")}), 500
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


def _regenerate_all_dashboards():
    import scripts.postgres_to_dashboard as pgdash
    accounts = _load_accounts().get("accounts", [])
    aliases = [a["alias"] for a in accounts] if accounts else ["combined"]
    for alias in aliases:
        try:
            data = pgdash.generate_dashboard_data(PERSONAL_USER_ID, alias)
            if data:
                path = os.path.join(DATA_DIR, f"dashboard_{alias}_{PERSONAL_USER_ID}.json")
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2, ensure_ascii=False, default=str)
        except Exception:
            pass


# ------------------------------------------------------------------
# Dashboard
# ------------------------------------------------------------------
DASHBOARD_SLICES = {
    "overview": {
        "accountId", "asOfDate", "generatedAt", "baseCurrency", "fxRates", "isDemo",
        "historyRange", "rangeSummaries", "summary", "performance",
        "flowSummary", "history", "historyTwr", "historyMwr", "historySimpleReturns", "historyAdjustedReturns",
        "dailyFlow", "dailyPnL", "monthlyRealGains",
        "balanceBreakdown", "metrics", "benchmarks",
        "changeInNav", "leverageMetrics", "cashflowWaterfall", "positionAttribution",
        "fxExposure", "slbIncome", "enhancedCashflow", "dividendTracker"
    },
    "positions": {
        "accountId", "asOfDate", "openPositions", "optionEAE", "isDemo",
        "priorPeriodPositions", "netStockPositions", "slb",
        "changeInNav", "tradePnLAnalysis", "dividends", "positionAttribution",
        "positionTimeline", "riskRadar", "optionsStrategyLens", "corporateActionImpact"
    },
    "performance": {
        "accountId", "asOfDate", "dailyPnL", "tradePnLAnalysis", "isDemo",
        "monthlyTradeStats", "benchmarks", "mtmPerformanceSummary",
        "changeInNav", "transactionFees", "history", "monthlyReturns",
        "tradeBehavior", "costBreakdown", "leverageMetrics",
        "tradingHeatmap", "tradeRankings", "feeErosion", "timingAttribution"
    },
    "details": {
        "accountId", "asOfDate", "trades", "dividends", "cashTransactions", "isDemo",
        "transactionFees", "corporateActions", "stmtFunds",
        "changeInNavDetails", "conversionRates", "changeInNav",
        "taxSummary", "cashflowWaterfall",
        "orderExecution", "washSaleAlerts"
    },
    "changes": {
        "accountId", "asOfDate", "baseCurrency", "isDemo",
        "positionChanges", "latestDayTrades", "costBasisHoldings", "soldAnalysis",
        "balanceBreakdown", "changeInNav", "dailyPnL"
    }
}


def _slice_payload(payload, slice_name):
    keys = DASHBOARD_SLICES.get(slice_name)
    if not keys:
        return payload
    return {k: payload.get(k) for k in keys if k in payload}


def _generate_dashboard_for_account(account_id: str):
    cache_key = f"dashboard:{PERSONAL_USER_ID}:{account_id}"
    try:
        cached = redis_conn.get(cache_key)
        if cached:
            return json.loads(cached)
    except Exception:
        pass

    json_path = os.path.join(DATA_DIR, f"dashboard_{account_id}_{PERSONAL_USER_ID}.json")
    if not os.path.exists(json_path):
        # 大小写不敏感匹配（如 u12345678 -> U12345678）
        target_lower = os.path.basename(json_path).lower()
        try:
            for f in os.listdir(DATA_DIR):
                if f.lower() == target_lower:
                    json_path = os.path.join(DATA_DIR, f)
                    break
        except Exception:
            pass
    if os.path.exists(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            try:
                redis_conn.setex(cache_key, 300, json.dumps(data, ensure_ascii=False, default=str))
            except Exception:
                pass
            return data
        except Exception:
            pass

    import scripts.postgres_to_dashboard as pgdash
    data = pgdash.generate_dashboard_data(PERSONAL_USER_ID, account_id)
    if data:
        try:
            redis_conn.setex(cache_key, 300, json.dumps(data, ensure_ascii=False, default=str))
        except Exception:
            pass
        try:
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False, default=str)
        except Exception:
            pass
        return data

    demo_path = os.path.join(DATA_DIR, "demo_dashboard.json")
    if os.path.exists(demo_path):
        try:
            with open(demo_path, "r", encoding="utf-8") as f:
                demo = json.load(f)
            demo["isDemo"] = True
            return demo
        except Exception:
            pass
    return None


@app.route("/api/dashboard/<alias>")
def api_dashboard(alias):
    payload = _generate_dashboard_for_account(alias)
    if payload is None:
        return jsonify({"error": "Data not found"}), 404
    resp = jsonify(payload)
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return resp


@app.route("/api/dashboard/<alias>/<slice_name>")
def api_dashboard_slice(alias, slice_name):
    payload = _generate_dashboard_for_account(alias)
    if payload is None:
        return jsonify({"error": "Data not found"}), 404
    resp = jsonify(_slice_payload(payload, slice_name))
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return resp


# ------------------------------------------------------------------
# Manual FlexQuery sync (async, polled from frontend)
# ------------------------------------------------------------------
_manual_sync_jobs = {}


def _run_manual_sync(job_id: str, token: str, query_id: str):
    set_flex_credentials(token, query_id)
    _manual_sync_jobs[job_id]["status"] = "running"
    _manual_sync_jobs[job_id]["message"] = "开始从 IB 拉取数据..."
    try:
        result = flex_sync_job(PERSONAL_USER_ID)
        if result.get("status") == "done":
            _regenerate_all_dashboards()
            _manual_sync_jobs[job_id]["status"] = "done"
            _manual_sync_jobs[job_id]["message"] = result.get("message", "同步完成")
            _manual_sync_jobs[job_id]["result"] = result
        else:
            _manual_sync_jobs[job_id]["status"] = "failed"
            _manual_sync_jobs[job_id]["message"] = result.get("error", "同步失败")
            _manual_sync_jobs[job_id]["result"] = result
    except Exception as e:
        _manual_sync_jobs[job_id]["status"] = "failed"
        _manual_sync_jobs[job_id]["message"] = str(e)


@app.route("/api/flex-sync", methods=["POST"])
@_require_auth
def api_flex_sync():
    settings = _load_settings()
    token = settings.get("token", "").strip()
    query_id = settings.get("query_id", "").strip()
    if not token or not query_id:
        return jsonify({"error": "FlexQuery token and query_id not configured"}), 400

    job_id = str(uuid.uuid4())
    _manual_sync_jobs[job_id] = {
        "status": "queued",
        "message": "等待开始...",
        "started_at": datetime.now().isoformat(),
        "result": None
    }
    t = threading.Thread(target=_run_manual_sync, args=(job_id, token, query_id), daemon=True)
    t.start()
    return jsonify({"success": True, "jobId": job_id})


@app.route("/api/flex-sync/status/<job_id>")
def api_flex_sync_status(job_id):
    job = _manual_sync_jobs.get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    return jsonify({"success": True, "job": job})


@app.route("/api/flex-sync/logs")
def api_flex_sync_logs():
    rows = execute("""
        SELECT id, status, message, started_at as created_at, completed_at
        FROM flex_sync_logs
        ORDER BY started_at DESC
        LIMIT 50
    """)
    return jsonify({"logs": [dict(r) for r in rows]})


@app.route("/api/flex-sync/logs/<log_id>")
def api_flex_sync_log_detail(log_id):
    row = execute_one("SELECT * FROM flex_sync_logs WHERE id = %s", (log_id,))
    if not row:
        return jsonify({"error": "Log not found"}), 404
    return jsonify(dict(row))


# ------------------------------------------------------------------
# Market data settings
# ------------------------------------------------------------------
MARKET_SETTINGS_FILE = os.path.join(CONFIG_DIR, "market_data_settings.json")


def _load_market_settings():
    if os.path.exists(MARKET_SETTINGS_FILE):
        with open(MARKET_SETTINGS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "sources": ["finnhub", "yahoo"],
        "update_interval_minutes": 30,
        "finnhub": {"enabled": True, "api_key": os.environ.get("FINNHUB_API_KEY", "")},
        "yahoo": {"enabled": True, "api_key": ""},
        "polygon": {"enabled": False, "api_key": ""},
        "alpaca": {"enabled": False, "api_key": ""},
        "webull": {"enabled": True, "api_key": ""},
        "tradier": {"enabled": False, "api_key": ""}
    }


def _save_market_settings(data):
    with open(MARKET_SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


@app.route("/api/market/settings", methods=["GET"])
def api_market_settings_get():
    return jsonify(_load_market_settings())


@app.route("/api/market/settings", methods=["POST"])
@_require_auth
def api_market_settings_post():
    data = request.get_json(force=True) or {}
    settings = _load_market_settings()
    if "sources" in data:
        settings["sources"] = data["sources"]
    if "update_interval_minutes" in data:
        v = int(data["update_interval_minutes"])
        settings["update_interval_minutes"] = max(5, min(v, 1440))
    for src in ["finnhub", "yahoo", "polygon", "alpaca", "webull", "tradier"]:
        if src in data:
            settings[src] = {**settings.get(src, {}), **data[src]}
    _save_market_settings(settings)
    # reschedule market data job if scheduler is available
    try:
        scheduler = globals().get("_scheduler")
        if scheduler:
            scheduler.reschedule_job(
                "market_data_update",
                trigger="interval",
                minutes=settings["update_interval_minutes"]
            )
    except Exception:
        pass
    return jsonify({"success": True, "settings": settings})


# ------------------------------------------------------------------
# Market data (async with polling)
# ------------------------------------------------------------------
_manual_market_jobs = {}


@app.route("/api/market/prices", methods=["GET"])
def api_market_prices():
    rows = execute(
        "SELECT symbol, price, updated_at, source FROM market_prices WHERE user_id = %s ORDER BY symbol",
        (PERSONAL_USER_ID,),
    )
    result = [
        {
            "symbol": r["symbol"],
            "price": float(r["price"]) if r["price"] is not None else None,
            "updatedAt": r["updated_at"].isoformat() if r["updated_at"] else None,
            "source": r["source"],
        }
        for r in rows
    ]
    return jsonify(result)


def _run_market_update(job_id: str):
    _manual_market_jobs[job_id]["status"] = "running"
    _manual_market_jobs[job_id]["message"] = "正在刷新股价..."
    try:
        from scripts.market_data import update_market_prices
        update_market_prices()
        _manual_market_jobs[job_id]["status"] = "done"
        _manual_market_jobs[job_id]["message"] = "股价刷新完成"
    except Exception as e:
        _manual_market_jobs[job_id]["status"] = "failed"
        _manual_market_jobs[job_id]["message"] = str(e)


@app.route("/api/market/update", methods=["POST"])
@_require_auth
def api_market_update():
    job_id = str(uuid.uuid4())
    _manual_market_jobs[job_id] = {
        "status": "queued",
        "message": "等待开始...",
        "started_at": datetime.now().isoformat(),
    }
    t = threading.Thread(target=_run_market_update, args=(job_id,), daemon=True)
    t.start()
    return jsonify({"success": True, "jobId": job_id})


@app.route("/api/market/update/status/<job_id>")
def api_market_update_status(job_id):
    job = _manual_market_jobs.get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    return jsonify({"success": True, "job": job})


@app.route("/api/market/test/<source>", methods=["POST"])
@_require_auth
def api_market_test(source):
    data = request.get_json(force=True) or {}
    api_key = data.get("api_key", "")
    try:
        if source == "finnhub":
            import requests
            resp = requests.get(
                "https://finnhub.io/api/v1/quote",
                params={"symbol": "AAPL", "token": api_key},
                timeout=10,
            )
            r = resp.json()
            price = r.get("c")
            if price is not None and float(price) > 0:
                return jsonify({"success": True, "price": float(price), "sample": "AAPL"})
            return jsonify({"success": False, "error": r.get("error") or "无法获取有效价格，请检查 API Key"}), 400
        elif source == "yahoo":
            import yfinance as yf
            df = yf.download("AAPL", period="5d", interval="1d", progress=False)
            price = float(df["Close"].dropna().iloc[-1]) if not df.empty else None
            if price and price > 0:
                return jsonify({"success": True, "price": price, "sample": "AAPL"})
            return jsonify({"success": False, "error": "Yahoo 获取不到数据"}), 400
        elif source == "polygon":
            import requests
            resp = requests.get(
                "https://api.polygon.io/v2/aggs/ticker/AAPL/prev",
                params={"apiKey": api_key},
                timeout=10,
            )
            r = resp.json()
            results = r.get("results", [])
            if results:
                price = results[0].get("c")
                if price is not None and float(price) > 0:
                    return jsonify({"success": True, "price": float(price), "sample": "AAPL"})
            return jsonify({"success": False, "error": r.get("error") or "无法获取有效价格，请检查 API Key"}), 400
        elif source == "webull":
            try:
                from webull import webull
                wb = webull()
                resp = wb.get_quote("AAPL")
                price = resp.get("close")
                if price is not None and float(price) > 0:
                    return jsonify({"success": True, "price": float(price), "sample": "AAPL"})
                return jsonify({"success": False, "error": "Webull 返回数据异常"}), 400
            except ImportError:
                return jsonify({"success": False, "error": "webull 库未安装"}), 400
            except Exception as e:
                return jsonify({"success": False, "error": str(e)}), 400
        elif source == "tradier":
            import requests
            if not api_key:
                return jsonify({"success": False, "error": "API Key 不能为空"}), 400
            headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}
            resp = requests.get(
                "https://api.tradier.com/v1/markets/quotes?symbols=AAPL",
                headers=headers,
                timeout=10,
            )
            r = resp.json()
            quotes = r.get("quotes", {})
            quote = quotes.get("quote") if isinstance(quotes.get("quote"), dict) else (quotes.get("quote", [])[0] if isinstance(quotes.get("quote"), list) and quotes.get("quote") else None)
            if quote and quote.get("last") is not None and float(quote["last"]) > 0:
                return jsonify({"success": True, "price": float(quote["last"]), "sample": "AAPL"})
            return jsonify({"success": False, "error": "无法获取有效价格，请检查 API Key 或切换为 Sandbox Token"}), 400
        elif source == "alpaca":
            import requests
            if ":" not in api_key:
                return jsonify({"success": False, "error": "格式应为 PKID:SECRET"}), 400
            key_id, secret = api_key.split(":", 1)
            resp = requests.get(
                "https://data.alpaca.markets/v2/stocks/AAPL/trades/latest",
                headers={"APCA-API-KEY-ID": key_id, "APCA-API-SECRET-KEY": secret},
                timeout=10,
            )
            r = resp.json()
            trade = r.get("trade", {})
            price = trade.get("p")
            if price is not None and float(price) > 0:
                return jsonify({"success": True, "price": float(price), "sample": "AAPL"})
            return jsonify({"success": False, "error": r.get("message") or "无法获取有效价格，请检查 API Key"}), 400
        else:
            return jsonify({"success": False, "error": "未知数据源"}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/market/test/yahoo/option", methods=["POST"])
@_require_auth
def api_market_test_yahoo_option():
    """测试 Yahoo Finance 期权行情（示例：QQQ 远期看涨期权，流动性高且不易过期）。"""
    try:
        import yfinance as yf
        sample_symbol = "QQQ  270319C00480000"
        underlying = "QQQ"
        expiry = "2027-03-19"
        opt_type = "C"
        yahoo_sym = "QQQ270319C00480000"

        ticker = yf.Ticker(underlying)
        if expiry not in ticker.options:
            return jsonify({"success": False, "error": "该到期日暂无期权数据"}), 400
        chain = ticker.option_chain(expiry)
        df = chain.calls if opt_type == "C" else chain.puts
        row = df[df["contractSymbol"] == yahoo_sym]
        if row.empty:
            return jsonify({"success": False, "error": "未找到示例期权合约"}), 400
        price = row.iloc[0]["lastPrice"]
        if price is not None and float(price) > 0:
            return jsonify({"success": True, "price": float(price), "sample": sample_symbol})
        return jsonify({"success": False, "error": "获取到价格为空"}), 400
    except ImportError:
        return jsonify({"success": False, "error": "yfinance 库未安装"}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ------------------------------------------------------------------
# Webull credentials (for options data)
# ------------------------------------------------------------------
WEBULL_CREDENTIALS_FILE = os.path.join(CONFIG_DIR, "webull_credentials.json")


def _load_webull_credentials():
    if os.path.exists(WEBULL_CREDENTIALS_FILE):
        with open(WEBULL_CREDENTIALS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_webull_credentials(data):
    with open(WEBULL_CREDENTIALS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


@app.route("/api/market/webull/status", methods=["GET"])
def api_webull_status():
    creds = _load_webull_credentials()
    return jsonify({
        "success": True,
        "loggedIn": bool(creds.get("access_token")),
        "email": creds.get("email", "")
    })


@app.route("/api/market/webull/mfa", methods=["POST"])
@_require_auth
def api_webull_mfa():
    data = request.get_json(force=True) or {}
    account = data.get("email", "").strip()
    if not account:
        return jsonify({"success": False, "error": "账号不能为空"}), 400
    try:
        from webull import webull
        wb = webull()
        result = wb.get_mfa(account)
        if result:
            return jsonify({"success": True, "message": "验证码已发送"})
        return jsonify({"success": False, "error": "发送验证码失败"}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/market/webull/token", methods=["POST"])
@_require_auth
def api_webull_token():
    """手动注入 Webull Token（绕过登录/拼图验证）。"""
    data = request.get_json(force=True) or {}
    access_token = data.get("access_token", "").strip()
    refresh_token = data.get("refresh_token", "").strip()
    did = data.get("did", "").strip()
    uuid_val = data.get("uuid", "").strip()
    token_expire = data.get("token_expire", "").strip()
    email = data.get("email", "").strip()

    if not access_token:
        return jsonify({"success": False, "error": "access_token 不能为空"}), 400

    creds = {
        "email": email,
        "access_token": access_token,
        "refresh_token": refresh_token,
        "did": did,
        "uuid": uuid_val,
        "token_expire": token_expire,
    }
    _save_webull_credentials(creds)
    return jsonify({"success": True, "message": "Token 已保存"})


@app.route("/api/market/webull/login", methods=["POST"])
@_require_auth
def api_webull_login():
    data = request.get_json(force=True) or {}
    email = data.get("email", "").strip()
    password = data.get("password", "").strip()
    device_name = data.get("device_name", "IBDashboard").strip()
    mfa_code = data.get("mfa_code", "").strip()

    if not email or not password:
        return jsonify({"success": False, "error": "账号和密码不能为空"}), 400

    try:
        from webull import webull
        wb = webull()
        result = wb.login(email, password, device_name, mfa_code)
        if "accessToken" not in result or not result.get("accessToken"):
            return jsonify({"success": False, "error": result.get("msg") or "登录失败"}), 400

        creds = {
            "email": email,
            "password_encrypted": encrypt_token(password),
            "device_name": device_name,
            "access_token": wb._access_token,
            "refresh_token": wb._refresh_token,
            "token_expire": wb._token_expire,
            "uuid": wb._uuid,
            "account_id": wb._account_id,
        }
        _save_webull_credentials(creds)
        return jsonify({"success": True, "message": "登录成功"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/market/webull/logout", methods=["POST"])
@_require_auth
def api_webull_logout():
    if os.path.exists(WEBULL_CREDENTIALS_FILE):
        os.remove(WEBULL_CREDENTIALS_FILE)
    return jsonify({"success": True, "message": "已退出登录"})


# ------------------------------------------------------------------
# Static files (React frontend)
# ------------------------------------------------------------------
react_dist = os.path.join(APP_DIR, "web", "dist")

@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def serve_react(path):
    if path and os.path.exists(os.path.join(react_dist, path)):
        return send_from_directory(react_dist, path)
    return send_from_directory(react_dist, "index.html")


# ------------------------------------------------------------------
# Main
# ------------------------------------------------------------------
if __name__ == "__main__":
    from apscheduler.schedulers.background import BackgroundScheduler
    from scripts.market_data import scheduled_update_all

    _scheduler = BackgroundScheduler()
    market_interval = _load_market_settings().get("update_interval_minutes", 30)
    _scheduler.add_job(
        scheduled_update_all,
        "interval",
        minutes=market_interval,
        id="market_data_update",
        replace_existing=True
    )
    _reschedule_flex_sync(_scheduler)
    _scheduler.start()
    print(f"📈 Market data scheduler started (every {market_interval} min)")

    print("🚀 Personal server running at http://localhost:8081")
    app.run(host="0.0.0.0", port=8081, debug=False)
