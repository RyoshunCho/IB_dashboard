# IB Dashboard

SaaS 版 IB 投资组合看板，支持多账户、多租户、IB FlexQuery 自动同步。

---

## 技术栈

- **后端**: Python 3.11 + Flask + Gunicorn
- **数据库**: PostgreSQL 15
- **缓存/队列**: Redis
- **前端**: React + Vite
- **任务队列**: RQ (Redis Queue)
- **代理（可选）**: Clash Meta (Docker)

---

## 本地开发（macOS）

### 1. 安装依赖

```bash
cd ib_dashboard
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cd web
npm install
```

### 2. 启动 PostgreSQL & Redis

确保本地已安装并启动服务：

```bash
brew services start postgresql@15
brew services start redis
```

创建数据库：

```bash
createdb ib_dashboard
psql -d ib_dashboard -f db/schema.sql
```

### 3. 启动开发服务器

**前端（端口 5173）**

```bash
cd web
npm run dev
```

**后端（端口 8080）**

```bash
cd ib_dashboard
source .venv/bin/activate
python server_saas.py
```

**RQ Worker（后台任务）**

```bash
cd ib_dashboard
source .venv/bin/activate
rq worker --url redis://localhost:6379/0
```

### 4. 本地访问

打开浏览器访问 `http://localhost:5173`（前端 DevServer 会代理 API 到 8080）。

---

## NAS 生产部署（Debian / Linux）

### 环境信息

- **NAS IP**: `YOUR_NAS_IP`
- **域名**: `https://ib.yourusername.com`（通过 Cloudflare Tunnel）
- **后端端口**: `1995`（Gunicorn）
- **数据库**: PostgreSQL 15 @ `localhost:5432`
- **缓存**: Redis @ `localhost:6379`
- **代理**: Clash Meta @ `localhost:7890`

### 1. 初始化数据库

```bash
sudo -u postgres psql -c "CREATE DATABASE ib_dashboard;"
sudo -u postgres psql -d ib_dashboard -f /home/yourusername/ib_dashboard/db/schema.sql
```

### 2. 安装 Python 依赖

```bash
cd /home/yourusername/ib_dashboard
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. 编译前端静态资源

```bash
cd /home/yourusername/ib_dashboard/web
npm install
npm run build
```

### 4. Gunicorn 启动

```bash
cd /home/yourusername/ib_dashboard
source .venv/bin/activate
gunicorn -w 2 -b 0.0.0.0:1995 --timeout 120 server_saas:app
```

### 5. Systemd 服务（已配置）

已注册两个 systemd 服务并 `enable`：

- **`ib-dashboard.service`** — Gunicorn Web 服务
- **`ib-dashboard-worker.service`** — RQ Worker

管理命令：

```bash
sudo systemctl restart ib-dashboard.service
sudo systemctl restart ib-dashboard-worker.service
sudo systemctl status ib-dashboard.service
```

### 6. Cloudflare Tunnel 域名配置

使用已有的 `nas-tunnel`（Tunnel ID: `2d63cb9c-...`）。

在 Cloudflare Zero Trust Dashboard → Networks → Tunnels → `nas-tunnel` → **Public Hostname** 中添加：

- **Subdomain**: `ib`
- **Domain**: `yourusername.com`
- **Type**: HTTP
- **URL**: `localhost:1995`

NAS 本地 `/etc/cloudflared/config.yml` 已包含对应 ingress 规则。

### 7. Clash 代理（用于 IB FlexQuery）

IB Flex Web Service 在中国大陆访问可能超时，NAS 上部署了 Clash 容器作为出站代理。

**代理地址**: `http://127.0.0.1:7890`
**Web 面板**: `http://YOUR_NAS_IP:9090/ui/`

管理：

```bash
cd ~/clash
docker compose restart
docker logs clash -f
```

后端代码已配置 `IB_PROXIES = {"http": "http://127.0.0.1:7890", ...}`，自动对 IB API 请求走代理。

---

## 已知问题与修复记录

### 1. `positions` 表缺失列导致导入失败

**现象**: 自动同步/上传 XML 后显示 `Import failed`

**原因**: `positions` 表缺少 `position_value_in_base` 和 `mark_price_in_base`

**修复**:

```sql
ALTER TABLE positions
ADD COLUMN IF NOT EXISTS position_value_in_base numeric,
ADD COLUMN IF NOT EXISTS mark_price_in_base numeric;
```

### 2. Dashboard 500：`no such column: currency`

**现象**: 数据导入成功后，打开看板显示 `数据加载失败 HTTP 500`

**原因**: `sqlite_to_dashboard.py` 的 `get_fx_rates` 直接从 `archive_account_information` 读取 `currency`，但部分 IB XML 里该表没有这个字段。

**修复**: 在 `scripts/sqlite_to_dashboard.py` 中增加 `_get_base_currency` 兼容函数，优先读 `archive_account_information`，fallback 到 `archive_equity_summary_by_report_date_in_base`。

### 3. 历史数据只有 65 天

**现象**: 明明上传了几百天的 XML，但 NAV 只显示最近几十天

**原因**: `utils/quotas.py` 中免费用户默认 `max_history_months = 3`，每次导入后会自动清理 3 个月前的数据。

**修复**: 将 `max_history_months` 默认值改为 `99999`（或在数据库里针对具体用户修改）：

```sql
UPDATE user_profiles SET max_history_months = 99999 WHERE user_id = 'YOUR_USER_ID';
```

### 4. Worker 报错被吞成 "Import failed"

**原因**: `workers/jobs.py` 读取错误时只检查了 `result['error']`，但实际字段是 `error_message`。

**修复**: 将 `msg = result.get('error') or result.get('message') or 'Import failed'` 改为同时读取 `error_message`。

### 5. 游客切换 Tab 无反应 / Demo 数据空白

**现象**: 未登录游客可以看到所有导航标签，但点击「持仓 / 业绩 / 明细 / 变动」后页面没切换，或切换后显示大量空白。

**原因**（两层）：
1. **前端路由**: `App.jsx` 在同步 URL Tab 参数时加了 `if (!accounts.length) return;`，游客 `accounts` 为空导致 `activeTab` 永远卡在 `overview`。
2. **后端切片**: `_slice_payload` 按 `DASHBOARD_SLICES` 过滤 Demo 数据，导致不同 Tab 拿到的字段被截断；例如 `positions` slice 里没有 `summary`，`performance` slice 里没有 `trades` / `metrics`。

**修复**:
- 前端：移除 `accounts.length` 判断，URL Tab 无条件同步到 store；同时修复 `loadOverview` 覆盖式 set 造成的并发竞态。
- 后端：`_slice_payload` 对 `isDemo: true` 的 payload 直接返回完整 JSON，不再切片。
- Demo 数据：给 `demo_dashboard.json` 补全了原本为空的示例字段（benchmarks、leverageMetrics、mtmPerformanceSummary、tradingHeatmap、tradeRankings、washSaleAlerts、orderExecution.fills、positionChanges.changes、changeInNavDetails、taxSummary、cashflowWaterfall、corporateActionImpact.events、feeErosion.byMonth 等）。

---

## 目录结构

```
ib_dashboard/
├── server_saas.py          # Flask 后端入口
├── workers/
│   ├── jobs.py             # RQ 后台任务（导入、FlexQuery 同步）
├── scripts/
│   ├── xml_to_postgres.py  # XML 导入器
│   ├── sqlite_to_dashboard.py  # Dashboard JSON 生成器（SQLite 桥接）
│   ├── postgres_to_dashboard.py  # PG → 临时 SQLite → JSON
│   ├── auto_sync.py        # 定时自动同步脚本
│   └── generate_dashboards.py
├── db/
│   ├── schema.sql          # PostgreSQL 建表脚本
│   └── postgres_client.py  # DB 连接封装
├── web/                    # React 前端
│   ├── src/
│   └── dist/               # 生产构建产物
└── uploads/                # 上传的 XML / Flex 同步文件
```

---

## 常用命令

### 重新导入某用户全部 XML

```bash
cd /home/yourusername/ib_dashboard
source .venv/bin/activate
python3 reimport_all.py
```

### 手动触发 FlexQuery 同步（测试用）

```bash
cd /home/yourusername/ib_dashboard
source .venv/bin/activate
python3 -c "
from workers.jobs import flex_sync_job
print(flex_sync_job('YOUR_USER_ID'))
"
```

### 查看 RQ 队列状态

```bash
rq info --url redis://localhost:6379/0
```

---

## 实时行情刷新（Finnhub + Yahoo）

### 原理

- 系统每 **30 分钟** 自动从 **Finnhub** 拉取持仓中股票/ETF 的实时报价（free tier: 60 calls/minute）
- Finnhub 找不到的 symbol 自动 fallback 到 **Yahoo Finance** (`yfinance`)
- 期权、债券类 symbol 会被过滤，不参与实时刷新
- 价格写入 `market_prices` 表，Dashboard 生成时优先用实时价覆盖 XML 中的 `mark_price` 和 `position_value`

### 本地开发启动时

`server_saas.py` 的 `if __name__ == '__main__':` 块会自动启动 `BackgroundScheduler`：

```
📈 Market data scheduler started (every 30 min)
```

### 生产环境（NAS）

Gunicorn 多 worker 不会执行 `__main__` 块，所以不会重复启动 scheduler。推荐用 **systemd timer** 或 **cron** 代替：

```bash
# /etc/cron.d/ib-market-data
*/30 * * * * cd /home/yourusername/ib_dashboard && source .venv/bin/activate && python3 -c "from scripts.market_data import scheduled_update_all; scheduled_update_all()" >> /tmp/ib_market.log 2>&1
```

### 手动执行一次

```bash
cd /home/yourusername/ib_dashboard
source .venv/bin/activate
python3 -c "from scripts.market_data import scheduled_update_all; scheduled_update_all()"
```

---

## 更新记录

### 2026-04-20

**修复 1：杠杆 & 资金效率板块数据错误 + 单位不跟随货币切换**

- **问题（后端）**：`scripts/sqlite_to_dashboard.py` 的 `get_leverage_metrics` 完全依赖 `archive_open_position.asset_category` 字段进行分类汇总，且缺少 `CAST(position_value AS REAL)` 转换。当该字段为空或格式异常时，股票/ETF/期权市值大量漏算，combined 账户甚至出现 `netLiquidation=-0.0`、`stockMarketValue=0.0` 等错误结果，导致杠杆率和总敞口严重失真。
- **问题（前端）**：`OverviewTab.jsx` 的「杠杆 & 资金效率」板块直接显示原始数值，没有使用 `convertCurrency`，因此点击顶部 Hero 区域的 USD/CNH 货币切换按钮时，该板块的金额始终显示为基础货币（¥），不会随用户选择切换。
- **修复内容**：
  - `scripts/sqlite_to_dashboard.py`：
    - 在 `get_leverage_metrics` 中增加 `infer_category` 逻辑（与 `balanceBreakdown` 保持一致），当 `asset_category` 为空时根据 symbol/description 自动推断股票/ETF/期权。
    - SQL 中增加 `CAST(position_value AS REAL)` 与 `CAST(fx_rate_to_base AS REAL)`，避免文本类型导致乘法失效。
    - 在 `generate_dashboard_data` 中增加交叉校验：用 `balanceBreakdown` 中已校验过的 `stockValue`/`etfValue`/`optionValue`/`netLiquidation` 覆盖修正 `leverageMetrics`，确保两侧数据绝对一致，并重新计算 `grossExposure` 与 `leverageRatio`。
  - `web/src/components/tabs/OverviewTab.jsx`：为「杠杆 & 资金效率」板块的所有金额字段（净资产、股票市值、ETF 市值、期权市值、总敞口、累计利息成本）统一加上 `convertCurrency(..., displayCurrency, baseCurrency, fxRates)`，使其与首页 KPI 行为一致：点击 **USD** 显示美元 `$`，点击 **CNH/BASE** 显示人民币 `¥`。
- **部署**：已重新构建前端静态资源并上传服务器，清除 Redis 缓存与旧 dashboard JSON，数据已重新生成。

**修复 2：持仓明细（Positions）combined 账户市价显示错误**

- **问题**：`get_latest_positions` 在 `account_id=None`（combined/合并账户）时，使用 `mark_price_in_base`（基础货币单价）作为 `markPrice` 返回给前端。对于非 USD 持仓（如法兰克福交易所 GDR `HY9H`，原始收盘价 EUR 690.0），前端却显示为 CNH 4,702.76，币种与数值严重不匹配。同时前端计算数量时使用 `positionValue / markPrice`，导致币种不一致时数量也错误。
- **修复内容**：
  - `scripts/sqlite_to_dashboard.py`：
    - combined 分支中，`markPrice` 改为使用原始 `mark_price`（原始币种收盘价），不再使用 `mark_price_in_base`。
    - `processed_rows` 中额外追加 `quantity` 字段，避免前端通过 `positionValue / markPrice` 反推数量。
    - 单账户分支同样在 `processed_rows` 中追加 `quantity`。
    - `live_price` 覆盖逻辑统一使用 `quantity` 字段计算，避免依赖 `positionValue / markPrice`。
  - `web/src/components/tabs/PositionsTab.jsx`：
    - 数量计算优先使用后端返回的 `p.quantity`，fallback 到 `positionValue / markPrice`。
    - 未实现盈亏汇总同样优先使用 `p.quantity`。
- **效果**：combined 账户持仓明细中，`HY9H` 等外币标的现在正确显示原始收盘价（如 EUR 690.0），市值仍保持 base currency 汇总值（CNH 940,552.80），数量固定为实际股数（200）。当 Yahoo/Finnhub 获取不到实时价格时，自动回退到 XML 报表中的收盘价。

### 2026-04-20（推广版 & 移动端适配 & 数据修复）

**修复 3：真实数据被 Demo 覆盖（大小写匹配问题）**

- **问题**：`accounts_config.json` 中的账户 id 是小写的 `u12672188`，但数据文件名是 `dashboard_U12345678_...json`（大写 U）。后端 `_generate_dashboard_for_account` 严格匹配大小写，找不到文件就退回到 `demo_dashboard.json`，导致切换账户后始终显示 Demo 数据（¥1,000,000）。
- **修复**：在 `_generate_dashboard_for_account` 中增加大小写不敏感匹配逻辑，找不到精确匹配时，遍历 `data/` 目录做 `lower()` 对比，确保无论前端传大写还是小写都能正确找到真实数据文件。
- **操作**：修改 `server_personal.py` → 重启 gunicorn → 清除 Redis 缓存。

**修复 4：推广组件（弹窗 + 加入群聊）与纯净版切换**

- **需求**：个人推广版需要微信群聊弹窗和"加入群聊"按钮，但给别人源码时要去掉这些推广元素。
- **实现**：
  - 新增 `web/src/config/features.js` — 总开关 `enablePromotion` + 文案配置（群名称、弹窗标题、二维码路径等）。
  - 新增 `web/src/components/promotion/` — `CommunityModal.jsx`（弹窗）、`CommunityButton.jsx`（按钮）。
  - 修改 `Layout.jsx` 集成按钮和弹窗；弹窗自动延时弹出，支持 ESC/遮罩/今日不再提示。
- **纯净版切换**：把 `features.js` 中 `enablePromotion: false`，重新构建 `npm run build` 即可，所有推广组件完全消失。
- **二维码**：把群二维码图片放到 `web/public/qrcode.png`，构建后自动复制到 `dist/`。

**修复 5：手机端适配**

- **导航栏**：
  - tabs 区域改为横向滚动（`overflow-x-auto` + 隐藏滚动条），防止小屏挤爆。
  - 按钮文字在手机上隐藏，只显示图标（💬 ❓ ⚙️），节省空间。
  - 更新时间、用户名在手机端隐藏；页面边距从 `px-6` 缩小为 `px-3 md:px-6`。
- **表格**：持仓页「期权到期提醒」的 12 列复杂网格加 `overflow-x-auto` + `min-w-[800px]`，小屏可左右滑动。
- **日历**：业绩页「盈亏日历」加 `overflow-x-auto` + `min-w-[300px]`，防止 7 列被压扁。
- **图表**：`index.css` 中 `.chart-container` 高度在移动端从 300px 降到 220px。

---

### 2025-04-19

**修复：成本基础重复计算导致持仓盈亏显示错误**

- **问题**：`option_eae`（期权行权）与 `archive_trade`（股票交易）的日期格式不一致（前者为 `YYYY-MM-DD` / `datetime.date`，后者为 `YYYYMMDD` 字符串）。这导致期权 Assignment（行权买入股票）无法与 `archive_trade` 中对应的股票买入记录匹配，被重复计算为独立的 BUY 事件。表现为：持仓"盈亏%"为正，但"未实现盈亏"为负。
- **影响范围**：所有通过 Put 行权获得股票的持仓（如 QQQ、XPEV 等）。
- **修复文件**：
  - `scripts/incremental_cost_basis.py`：统一 `option_eae.date` 为 `YYYYMMDD` 字符串后再匹配。
  - `scripts/sqlite_to_dashboard.py`：同上。
  - `web/src/components/tabs/PositionsTab.jsx`：前端增加兜底逻辑，`未实现盈亏 = 市值 - 成本价 × 当前数量`，确保即使后端数据异常，盈亏金额与盈亏百分比也不会矛盾。
- **数据修复**：在服务器上重新运行了 `refresh_user_account`，全量重算所有 symbol 的成本基础。

