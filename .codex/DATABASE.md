# Database

SQLAlchemy metadata is defined in `backend/models/accounts.py` and `backend/models/trading.py`; initialization and forward-compatible upgrades are in `backend/config/init_db.py` and `backend/config/desk_migration.py`. SQLite and PostgreSQL are supported. Existing data is upgraded in place; initialization refuses to create a replacement owner when a populated database is inconsistent.

Core identity tables: `users`, `user_settings`, `sessions`. Desk tables are user-scoped: `ai_providers`, `paper_wallets`, `journey_links`, `research_events`, `trading_events`, `operation_requests`, `guardian_settings`, `activity_logs`, scanner runs/results, candidate batches/candidates, analyses, `trading_sessions`, `stock_journeys`, `desk_orders`, and `desk_positions`.

Stock lifecycle: candidate batch → candidate → analysis → stock journey stage/decision → paper or authorized order → position → monitoring/guardian events → exit/P&L. Composite user foreign keys prevent cross-account links; request keys and unique constraints provide idempotency. Do not delete migrations or user-scoped rows during cleanup.
