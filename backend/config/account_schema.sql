CREATE TABLE users (
    id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin','trader','viewer')),
    disabled INTEGER NOT NULL DEFAULT 0, dhan_client_id TEXT, dhan_access_token TEXT,
    dhan_token_refreshed_at TEXT, trading_index TEXT NOT NULL DEFAULT 'NIFTY 50',
    automation_state TEXT NOT NULL DEFAULT 'off', automation_methods TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE TABLE risk_settings (
    id INTEGER PRIMARY KEY, max_positions INTEGER, capital_per_trade_pct REAL,
    cash_reserve_pct REAL, take_profit_pct REAL, stop_loss_pct REAL,
    max_daily_loss_inr REAL, screener_limit INTEGER, cycle_interval_seconds INTEGER
);
CREATE TABLE order_events (
    id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), created_at TEXT NOT NULL,
    action TEXT NOT NULL, symbol TEXT, side TEXT, quantity INTEGER, product TEXT,
    mode TEXT NOT NULL, status TEXT NOT NULL, detail TEXT
);
CREATE TABLE pending_orders (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), source TEXT NOT NULL,
    product TEXT NOT NULL, symbol TEXT NOT NULL, side TEXT NOT NULL, quantity INTEGER NOT NULL,
    price REAL NOT NULL, status TEXT NOT NULL, detail TEXT, created_at TEXT NOT NULL,
    correlation_id TEXT, broker_order_id TEXT
);
CREATE TABLE protective_stops (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), symbol TEXT NOT NULL,
    product TEXT NOT NULL, quantity INTEGER NOT NULL, stop_order_id TEXT NOT NULL,
    exit_side TEXT NOT NULL, trigger_price REAL NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE dhan_process_credential (
    id INTEGER PRIMARY KEY, access_token TEXT NOT NULL, refreshed_at TEXT NOT NULL
);
