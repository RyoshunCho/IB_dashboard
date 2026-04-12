-- IB Dashboard SaaS PostgreSQL Schema
-- Multi-tenant design with incremental cost-basis support

-- ------------------------------------------------------------------
-- 1. Users & Profiles
-- ------------------------------------------------------------------
-- ------------------------------------------------------------------
-- 2. User-linked IBKR Accounts
-- ------------------------------------------------------------------
-- ------------------------------------------------------------------
-- 3. XML Upload Audit
-- ------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS xml_uploads (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID,
    filename TEXT NOT NULL,
    file_md5 TEXT DEFAULT '',
    storage_path TEXT,
    stmt_date DATE,
    account_id TEXT,
    rows_inserted INT DEFAULT 0,
    status TEXT DEFAULT 'pending', -- pending, running, done, failed
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

-- ------------------------------------------------------------------
-- 4. Core Dashboard Tables (multi-tenant)
-- ------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS daily_nav (
    user_id UUID NOT NULL,
    account_id TEXT NOT NULL,
    date DATE NOT NULL,
    starting_value NUMERIC,
    ending_value NUMERIC,
    mtm NUMERIC,
    realized NUMERIC,
    dividends NUMERIC,
    interest NUMERIC,
    commissions NUMERIC,
    twr NUMERIC,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (account_id, date)
);

CREATE TABLE IF NOT EXISTS positions (
    user_id UUID NOT NULL,
    account_id TEXT NOT NULL,
    date DATE NOT NULL,
    symbol TEXT NOT NULL,
    description TEXT,
    asset_type TEXT,
    position_value NUMERIC,
    mark_price NUMERIC,
    PRIMARY KEY (account_id, date, symbol)
);

CREATE TABLE IF NOT EXISTS option_eae (
    user_id UUID NOT NULL,
    account_id TEXT NOT NULL,
    date DATE NOT NULL,
    symbol TEXT NOT NULL,
    description TEXT,
    underlying_symbol TEXT,
    strike NUMERIC,
    expiry TEXT,
    put_call TEXT,
    transaction_type TEXT NOT NULL,
    quantity NUMERIC,
    trade_price NUMERIC,
    mark_price NUMERIC,
    mtm_pnl NUMERIC,
    currency TEXT,
    PRIMARY KEY (account_id, date, symbol, transaction_type)
);

CREATE TABLE IF NOT EXISTS cash_report (
    user_id UUID NOT NULL,
    account_id TEXT NOT NULL,
    date DATE NOT NULL,
    currency TEXT NOT NULL,
    cash NUMERIC,
    PRIMARY KEY (account_id, date, currency)
);

-- ------------------------------------------------------------------
-- 5. Archive Tables (multi-tenant mirrors of IBKR XML nodes)
-- ------------------------------------------------------------------
-- These tables mirror whatever the XML parser discovers.
-- We create the most common ones explicitly; the parser can create
-- missing archive_* tables dynamically or we can pre-define them.

CREATE TABLE IF NOT EXISTS archive_trade (
    user_id UUID NOT NULL,
    stmt_date DATE NOT NULL,
    stmt_account_id TEXT,
    account_id TEXT,
    accrued_int TEXT,
    acct_alias TEXT,
    asset_category TEXT,
    brokerage_order_id TEXT,
    buy_sell TEXT,
    change_in_price TEXT,
    change_in_quantity TEXT,
    clearing_firm_id TEXT,
    close_price TEXT,
    commodity_type TEXT,
    conid TEXT,
    cost TEXT,
    currency TEXT,
    cusip TEXT,
    date_time TEXT,
    delivery_type TEXT,
    description TEXT,
    exch_order_id TEXT,
    exchange TEXT,
    expiry TEXT,
    ext_exec_id TEXT,
    fifo_pnl_realized TEXT,
    figi TEXT,
    fineness TEXT,
    fx_rate_to_base TEXT,
    holding_period_date_time TEXT,
    ib_commission TEXT,
    ib_commission_currency TEXT,
    ib_exec_id TEXT,
    ib_order_id TEXT,
    initial_investment TEXT,
    is_api_order TEXT,
    isin TEXT,
    issuer TEXT,
    issuer_country_code TEXT,
    level_of_detail TEXT,
    listing_exchange TEXT,
    model TEXT,
    mtm_pnl TEXT,
    multiplier TEXT,
    net_cash TEXT,
    notes TEXT,
    open_close_indicator TEXT,
    open_date_time TEXT,
    order_reference TEXT,
    order_time TEXT,
    order_type TEXT,
    orig_order_id TEXT,
    orig_trade_date TEXT,
    orig_trade_id TEXT,
    orig_trade_price TEXT,
    orig_transaction_id TEXT,
    position_action_id TEXT,
    principal_adjust_factor TEXT,
    proceeds TEXT,
    put_call TEXT,
    quantity TEXT,
    related_trade_id TEXT,
    related_transaction_id TEXT,
    report_date TEXT,
    rtn TEXT,
    security_id TEXT,
    security_id_type TEXT,
    serial_number TEXT,
    settle_date_target TEXT,
    strike TEXT,
    sub_category TEXT,
    symbol TEXT,
    taxes TEXT,
    trade_date TEXT,
    trade_id TEXT,
    trade_money TEXT,
    trade_price TEXT,
    trader_id TEXT,
    transaction_id TEXT,
    transaction_type TEXT,
    underlying_conid TEXT,
    underlying_listing_exchange TEXT,
    underlying_security_id TEXT,
    underlying_symbol TEXT,
    volatility_order_link TEXT,
    weight TEXT,
    when_realized TEXT,
    when_reopened TEXT
);

CREATE TABLE IF NOT EXISTS archive_option_eae (
    user_id UUID NOT NULL,
    stmt_date DATE NOT NULL,
    stmt_account_id TEXT,
    account_id TEXT,
    acct_alias TEXT,
    asset_category TEXT,
    commisions_and_tax TEXT,
    commodity_type TEXT,
    conid TEXT,
    cost_basis TEXT,
    currency TEXT,
    cusip TEXT,
    date TEXT,
    delivery_type TEXT,
    description TEXT,
    expiry TEXT,
    figi TEXT,
    fineness TEXT,
    fx_pnl TEXT,
    fx_rate_to_base TEXT,
    isin TEXT,
    issuer TEXT,
    issuer_country_code TEXT,
    listing_exchange TEXT,
    mark_price TEXT,
    model TEXT,
    mtm_pnl TEXT,
    multiplier TEXT,
    principal_adjust_factor TEXT,
    proceeds TEXT,
    put_call TEXT,
    quantity TEXT,
    realized_pnl TEXT,
    security_id TEXT,
    security_id_type TEXT,
    serial_number TEXT,
    strike TEXT,
    sub_category TEXT,
    symbol TEXT,
    trade_id TEXT,
    trade_price TEXT,
    transaction_type TEXT,
    underlying_conid TEXT,
    underlying_listing_exchange TEXT,
    underlying_security_id TEXT,
    underlying_symbol TEXT,
    weight TEXT
);

CREATE TABLE IF NOT EXISTS archive_open_position (
    user_id UUID NOT NULL,
    stmt_date DATE NOT NULL,
    stmt_account_id TEXT,
    account_id TEXT,
    accrued_int TEXT,
    acct_alias TEXT,
    asset_category TEXT,
    code TEXT,
    commodity_type TEXT,
    conid TEXT,
    cost_basis_money TEXT,
    cost_basis_price TEXT,
    currency TEXT,
    cusip TEXT,
    delivery_type TEXT,
    description TEXT,
    expiry TEXT,
    fifo_pnl_unrealized TEXT,
    figi TEXT,
    fineness TEXT,
    fx_rate_to_base TEXT,
    holding_period_date_time TEXT,
    isin TEXT,
    issuer TEXT,
    issuer_country_code TEXT,
    level_of_detail TEXT,
    listing_exchange TEXT,
    mark_price TEXT,
    model TEXT,
    multiplier TEXT,
    open_date_time TEXT,
    open_price TEXT,
    originating_order_id TEXT,
    originating_transaction_id TEXT,
    percent_of_nav TEXT,
    position TEXT,
    position_value TEXT,
    principal_adjust_factor TEXT,
    put_call TEXT,
    report_date TEXT,
    security_id TEXT,
    security_id_type TEXT,
    serial_number TEXT,
    side TEXT,
    strike TEXT,
    sub_category TEXT,
    symbol TEXT NOT NULL,
    underlying_conid TEXT,
    underlying_listing_exchange TEXT,
    underlying_security_id TEXT,
    underlying_symbol TEXT,
    vesting_date TEXT,
    weight TEXT
);

CREATE TABLE IF NOT EXISTS archive_transfer (
    user_id UUID NOT NULL,
    stmt_date DATE NOT NULL,
    stmt_account_id TEXT,
    account_id TEXT,
    acct_alias TEXT,
    asset_category TEXT,
    code TEXT,
    commodity_type TEXT,
    conid TEXT,
    cost_basis_money TEXT,
    currency TEXT,
    cusip TEXT,
    date TEXT,
    delivery_type TEXT,
    description TEXT,
    direction TEXT,
    figi TEXT,
    fineness TEXT,
    fx_rate_to_base TEXT,
    isin TEXT,
    issuer TEXT,
    issuer_country_code TEXT,
    level_of_detail TEXT,
    listing_exchange TEXT,
    model TEXT,
    multiplier TEXT,
    notes TEXT,
    open_date_time TEXT,
    position_amount TEXT,
    position_type TEXT,
    principal_adjust_factor TEXT,
    put_call TEXT,
    quantity TEXT,
    report_date TEXT,
    security_id TEXT,
    security_id_type TEXT,
    serial_number TEXT,
    side TEXT,
    strike TEXT,
    sub_category TEXT,
    symbol TEXT,
    trade_id TEXT,
    transaction_id TEXT,
    transaction_type TEXT,
    type TEXT,
    underlying_conid TEXT,
    underlying_listing_exchange TEXT,
    underlying_security_id TEXT,
    underlying_symbol TEXT,
    when_realized TEXT
);

CREATE TABLE IF NOT EXISTS archive_cash_report_currency (
    user_id UUID NOT NULL,
    stmt_date DATE NOT NULL,
    stmt_account_id TEXT,
    account_id TEXT,
    acct_alias TEXT,
    cash_balance TEXT,
    currency TEXT NOT NULL,
    ending_cash TEXT,
    ending_settled_cash TEXT,
    report_date TEXT,
    starting_cash TEXT,
    starting_settled_cash TEXT,
    total TEXT
);

CREATE TABLE IF NOT EXISTS archive_change_in_nav (
    user_id UUID NOT NULL,
    stmt_date DATE NOT NULL,
    stmt_account_id TEXT,
    account_id TEXT,
    acct_alias TEXT,
    commissions TEXT,
    dividends TEXT,
    ending_value TEXT,
    interest TEXT,
    mtm TEXT,
    realized TEXT,
    starting_value TEXT,
    twr TEXT
);

CREATE TABLE IF NOT EXISTS archive_statement_of_funds_line (
    user_id UUID NOT NULL,
    stmt_date DATE NOT NULL,
    stmt_account_id TEXT,
    account_id TEXT,
    acct_alias TEXT,
    activity_code TEXT,
    asset_category TEXT,
    currency TEXT,
    date TEXT,
    description TEXT,
    quantity TEXT,
    symbol TEXT,
    trade_id TEXT,
    transaction_id TEXT,
    type TEXT
);

CREATE TABLE IF NOT EXISTS archive_corporate_action (
    user_id UUID NOT NULL,
    stmt_date DATE NOT NULL,
    stmt_account_id TEXT,
    account_id TEXT,
    acct_alias TEXT,
    action_description TEXT,
    action_id TEXT,
    amount TEXT,
    asset_category TEXT,
    code TEXT,
    commodity_type TEXT,
    conid TEXT,
    cost_basis TEXT,
    currency TEXT,
    cusip TEXT,
    date_time TEXT,
    delivery_type TEXT,
    description TEXT,
    expiry TEXT,
    fifo_pnl_realized TEXT,
    figi TEXT,
    fineness TEXT,
    isin TEXT,
    issuer TEXT,
    issuer_country_code TEXT,
    listing_exchange TEXT,
    multiplier TEXT,
    principal_adjust_factor TEXT,
    proceeds TEXT,
    put_call TEXT,
    quantity TEXT,
    security_id TEXT,
    security_id_type TEXT,
    serial_number TEXT,
    strike TEXT,
    sub_category TEXT,
    symbol TEXT,
    transaction_id TEXT,
    transaction_type TEXT,
    underlying_conid TEXT,
    underlying_listing_exchange TEXT,
    underlying_security_id TEXT,
    underlying_symbol TEXT,
    when_realized TEXT,
    when_reopened TEXT
);

CREATE TABLE IF NOT EXISTS archive_mtm_performance_summary_underlying (
    user_id UUID NOT NULL,
    stmt_date DATE NOT NULL,
    stmt_account_id TEXT,
    account_id TEXT,
    acct_alias TEXT,
    asset_category TEXT,
    close_price TEXT,
    cost_basis_money TEXT,
    cost_basis_price TEXT,
    currency TEXT,
    description TEXT,
    fifo_pnl_unrealized TEXT,
    mtm_pnl TEXT,
    multiplier TEXT,
    orig_closing_price TEXT,
    position TEXT,
    position_value TEXT,
    prior_close_price TEXT,
    prior_position TEXT,
    prior_position_value TEXT,
    realized_pnl TEXT,
    symbol TEXT,
    underlying_conid TEXT
);

CREATE TABLE IF NOT EXISTS archive_net_stock_position (
    user_id UUID NOT NULL,
    stmt_date DATE NOT NULL,
    stmt_account_id TEXT,
    account_id TEXT,
    acct_alias TEXT,
    asset_category TEXT,
    currency TEXT,
    description TEXT,
    isin TEXT,
    issuer TEXT,
    issuer_country_code TEXT,
    listing_exchange TEXT,
    mark_price TEXT,
    multiplier TEXT,
    position TEXT,
    position_value TEXT,
    symbol TEXT
);

CREATE TABLE IF NOT EXISTS archive_prior_period_position (
    user_id UUID NOT NULL,
    stmt_date DATE NOT NULL,
    stmt_account_id TEXT,
    account_id TEXT,
    acct_alias TEXT,
    asset_category TEXT,
    commodity_type TEXT,
    conid TEXT,
    currency TEXT,
    cusip TEXT,
    date TEXT,
    delivery_type TEXT,
    description TEXT,
    expiry TEXT,
    figi TEXT,
    fineness TEXT,
    isin TEXT,
    issuer TEXT,
    issuer_country_code TEXT,
    listing_exchange TEXT,
    mark_price TEXT,
    model TEXT,
    multiplier TEXT,
    open_date_time TEXT,
    open_price TEXT,
    price TEXT,
    prior_mtm_pnl TEXT,
    principal_adjust_factor TEXT,
    put_call TEXT,
    security_id TEXT,
    security_id_type TEXT,
    serial_number TEXT,
    strike TEXT,
    sub_category TEXT,
    symbol TEXT,
    underlying_conid TEXT,
    underlying_listing_exchange TEXT,
    underlying_security_id TEXT,
    underlying_symbol TEXT,
    vesting_date TEXT,
    weight TEXT
);

CREATE TABLE IF NOT EXISTS archive_conversion_rate (
    user_id UUID NOT NULL,
    stmt_date DATE NOT NULL,
    stmt_account_id TEXT,
    from_currency TEXT NOT NULL,
    to_currency TEXT NOT NULL,
    rate TEXT,
    report_date TEXT
);

-- ------------------------------------------------------------------
-- 6. Incremental Cost Basis Snapshot
-- ------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cost_basis_snapshots (
    user_id UUID NOT NULL,
    account_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    total_qty NUMERIC DEFAULT 0,
    total_cost_avg NUMERIC DEFAULT 0,      -- Moving Weighted Average total cost
    total_cost_diluted NUMERIC DEFAULT 0,  -- Diluted Cost Basis total cost
    last_trade_date DATE,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (account_id, symbol)
);

-- ------------------------------------------------------------------
-- 7. Cost Basis History (optional, for rollback/debug)
-- ------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cost_basis_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    account_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    total_qty NUMERIC,
    total_cost_avg NUMERIC,
    total_cost_diluted NUMERIC,
    trade_date DATE,
    event_type TEXT, -- BUY, SELL, ASSIGNMENT, TRANSFER
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ------------------------------------------------------------------
-- 8. Import Audit & Schema Meta
-- ------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS _schema_meta (
    tag_name TEXT PRIMARY KEY,
    table_name TEXT,
    attributes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ------------------------------------------------------------------
-- 9. Admin Audit Logs
-- ------------------------------------------------------------------
CREATE INDEX idx_admin_audit_logs_admin ON admin_audit_logs(admin_id, created_at DESC);
CREATE INDEX idx_admin_audit_logs_target ON admin_audit_logs(target_type, target_id, created_at DESC);

-- ------------------------------------------------------------------
-- 10. FlexQuery Credentials & Sync Logs
-- ------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS flex_sync_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    status TEXT NOT NULL, -- running, done, failed, cancelled
    message TEXT,
    rows_inserted INT DEFAULT 0,
    account_id TEXT,
    upload_id UUID REFERENCES xml_uploads(id) ON DELETE SET NULL,
    job_id TEXT,
    started_at TIMESTAMPTZ DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

-- ------------------------------------------------------------------
-- 11. Indexes for common queries
-- ------------------------------------------------------------------

-- Real-time market prices from external data sources (Finnhub / Yahoo)
CREATE TABLE IF NOT EXISTS market_prices (
    user_id uuid,
    symbol text NOT NULL,
    price numeric,
    updated_at timestamp with time zone DEFAULT NOW(),
    source text,
    PRIMARY KEY (symbol)
);
