"""RQ background jobs for IB Dashboard Personal (single-user)."""
import os
import sys
import time
import uuid
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import requests
from db.postgres_client import get_cursor, execute_one
from scripts.xml_to_postgres import run_import
from scripts.incremental_cost_basis import refresh_user_account
from scripts.generate_dashboards import _write_json_and_cache
import scripts.postgres_to_dashboard as pgdash
from rq import get_current_job


PERSONAL_USER_ID = "personal"


def import_xml_job(user_id: str, file_path: str, upload_id: str = None):
    """Background job: import XML into PostgreSQL and refresh cost basis."""
    if upload_id is None:
        upload_id = str(uuid.uuid4())
        with get_cursor() as cur:
            cur.execute('''
                INSERT INTO xml_uploads (id, user_id, filename, file_md5, storage_path, status, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, NOW())
            ''', (upload_id, user_id, os.path.basename(file_path), '', file_path, 'running'))
    else:
        with get_cursor() as cur:
            cur.execute(
                "UPDATE xml_uploads SET status = 'running' WHERE id = %s",
                (upload_id,)
            )

    result = run_import(user_id, file_path, upload_id)

    if result['status'] == 'done' and result.get('account_id'):
        account_id = result['account_id']
        refresh_user_account(user_id, account_id)

        try:
            data = pgdash.generate_dashboard_data(user_id, account_id)
            if data:
                _write_json_and_cache(account_id, data, user_id)
            combined = pgdash.generate_dashboard_data(user_id, "combined")
            if combined:
                _write_json_and_cache("combined", combined, user_id)
        except Exception as e:
            print(f"Dashboard cache refresh failed: {e}")

        with get_cursor() as cur:
            cur.execute(
                "UPDATE xml_uploads SET account_id = %s WHERE id = %s",
                (account_id, upload_id)
            )

    return result


def _update_sync_status(user_id: str, status: str, message: str = None, rows_inserted: int = 0, account_id: str = None, upload_id: str = None, log_id: str = None):
    with get_cursor() as cur:
        if upload_id:
            cur.execute('''
                INSERT INTO flex_sync_logs (user_id, status, message, rows_inserted, account_id, upload_id, completed_at)
                VALUES (%s, %s, %s, %s, %s, %s, NOW())
                RETURNING id
            ''', (user_id, status, message, rows_inserted, account_id, upload_id))
        else:
            cur.execute('''
                INSERT INTO flex_sync_logs (user_id, status, message, rows_inserted, account_id, completed_at)
                VALUES (%s, %s, %s, %s, %s, NOW())
                RETURNING id
            ''', (user_id, status, message, rows_inserted, account_id))
        return cur.fetchone()["id"]


# In-memory credentials cache for personal mode
_flex_cred_cache = {}


def set_flex_credentials(token: str, query_id: str):
    _flex_cred_cache["token"] = token
    _flex_cred_cache["query_id"] = query_id


def get_flex_credentials():
    return _flex_cred_cache.get("token"), _flex_cred_cache.get("query_id")


def flex_sync_job(user_id: str, token: str = None, query_id: str = None):
    """Pull IB FlexQuery XML and import it."""
    if not token or not query_id:
        token, query_id = get_flex_credentials()
    if not token or not query_id:
        return {"status": "failed", "error": "No FlexQuery credentials found"}

    log_id = _update_sync_status(user_id, 'running', 'Started IB FlexQuery pull')

    current_job = get_current_job()
    job_id = current_job.id if current_job else None
    if log_id and job_id:
        with get_cursor() as cur:
            cur.execute('UPDATE flex_sync_logs SET job_id = %s WHERE id = %s', (job_id, log_id))

    send_request_url = f"https://ndcdyn.interactivebrokers.com/AccountManagement/FlexWebService/SendRequest?t={token}&q={query_id}&v=3"
    try:
        resp = requests.get(send_request_url, headers={"User-Agent": "Python/3.11"}, timeout=60, proxies=_get_proxies())
        resp.raise_for_status()
        send_text = resp.text
    except requests.RequestException as e:
        msg = f"SendRequest failed: {e}"
        _fail_log(log_id, msg)
        return {"status": "failed", "error": msg}

    import re
    ref_match = re.search(r'<ReferenceCode>([^<]+)</ReferenceCode>', send_text)
    if not ref_match:
        msg = f"SendRequest did not return ReferenceCode: {send_text[:500]}"
        _fail_log(log_id, msg)
        return {"status": "failed", "error": msg}

    reference_code = ref_match.group(1)
    ib_url = f"https://gdcdyn.interactivebrokers.com/AccountManagement/FlexWebService/GetStatement?q={reference_code}&t={token}&v=3"

    MAX_RETRIES = 30
    RETRY_DELAY = 15
    response_text = None
    error_msg = None

    try:
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                resp = requests.get(ib_url, headers={"User-Agent": "Python/3.11"}, timeout=120, proxies=_get_proxies())
                resp.raise_for_status()
                text = resp.text
            except requests.RequestException as e:
                error_msg = f"HTTP error on attempt {attempt}: {e}"
                time.sleep(RETRY_DELAY)
                continue

            if "ErrorCode>1019" in text:
                error_msg = f"Attempt {attempt}: Report still generating (1019), retrying..."
                time.sleep(RETRY_DELAY)
                continue
            if "ErrorCode>1018" in text:
                error_msg = f"Attempt {attempt}: Rate limited (1018), retrying..."
                time.sleep(RETRY_DELAY)
                continue
            if "ErrorCode>" in text:
                error_msg = f"IB API error: {text[:500]}"
                break
            if "FlexStatement" in text or "FlexQueryResponse" in text:
                response_text = text
                break
            else:
                error_msg = f"Unexpected response: {text[:500]}"
                break
    except Exception as e:
        error_msg = f"Exception during pull: {e}"

    if response_text is None:
        msg = error_msg or "Failed to pull data after all retries"
        _fail_log(log_id, msg)
        return {"status": "failed", "error": msg}

    APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    UPLOAD_DIR = os.path.join(APP_DIR, "uploads")
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"flex_sync_{timestamp}_personal.xml"
    save_path = os.path.join(UPLOAD_DIR, filename)
    with open(save_path, "w", encoding="utf-8") as f:
        f.write(response_text)

    upload_id = str(uuid.uuid4())
    with get_cursor() as cur:
        cur.execute('''
            INSERT INTO xml_uploads (id, user_id, filename, file_md5, storage_path, status, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, NOW())
        ''', (upload_id, user_id, filename, '', save_path, 'pending'))

    result = run_import(user_id, save_path, upload_id)
    account_id = result.get('account_id')

    if result['status'] == 'done' and account_id:
        refresh_user_account(user_id, account_id)
        try:
            data = pgdash.generate_dashboard_data(user_id, account_id)
            if data:
                _write_json_and_cache(account_id, data, user_id)
            combined = pgdash.generate_dashboard_data(user_id, "combined")
            if combined:
                _write_json_and_cache("combined", combined, user_id)
        except Exception as e:
            print(f"Dashboard cache refresh failed: {e}")

        with get_cursor() as cur:
            cur.execute(
                "UPDATE xml_uploads SET account_id = %s WHERE id = %s",
                (account_id, upload_id)
            )
        msg = f"Sync completed. Account {account_id}. Rows inserted: {result.get('rows_inserted', 0)}"
        _done_log(log_id, msg, result.get('rows_inserted', 0), account_id, upload_id)
        return {"status": "done", "upload_id": upload_id, "account_id": account_id, "rows_inserted": result.get('rows_inserted', 0)}
    else:
        msg = result.get('error') or result.get('message') or 'Import failed'
        _fail_log(log_id, msg)
        return {"status": "failed", "error": msg, "upload_id": upload_id}


def _get_proxies():
    IB_PROXY = os.environ.get("IB_PROXY", "")
    return {"http": IB_PROXY, "https": IB_PROXY} if IB_PROXY else None


def _fail_log(log_id, msg):
    with get_cursor() as cur:
        cur.execute('''
            UPDATE flex_sync_logs
            SET status = 'failed', message = %s, completed_at = NOW()
            WHERE id = %s
        ''', (msg, log_id))


def _done_log(log_id, msg, rows_inserted, account_id, upload_id):
    with get_cursor() as cur:
        cur.execute('''
            UPDATE flex_sync_logs
            SET status = 'done', message = %s, rows_inserted = %s, account_id = %s, upload_id = %s, completed_at = NOW()
            WHERE id = %s
        ''', (msg, rows_inserted, account_id, upload_id, log_id))
