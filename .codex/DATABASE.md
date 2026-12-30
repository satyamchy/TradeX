# Database

Paper decision evidence uses user-scoped `research_events` rows with source `paper_agent`. The session ID is in `position_ref`. Stage, symbol and creation time use indexed ledger fields and structured evidence lives in `details`. Query by half-open IST day boundaries converted to UTC. These events survive replacement of the session and are independent of the short dashboard activity list. No historical backfill or new table.

Opt-in paper schedules live in the current trading session JSON under `autopilot`. Missing means disabled. Status, heartbeat, last cycle, session day and latest report survive restart. The existing user-scoped order claims and session bar protect against duplicate fills. No schema migration.

SQLAlchemy metadata is defined in `backend/models/accounts.py` and `backend/models/trading.py`; initialization and forward-compatible upgrades are in `backend/config/init_db.py` and `backend/migrations/desk.py`. SQLite and PostgreSQL are supported. Existing data is upgraded in place; initialization refuses to create a replacement owner when a populated database is inconsistent.

Core identity tables: `users`, `user_settings`, `sessions`. Desk tables are user-scoped: `ai_providers`, `paper_wallets`, `journey_links`, `research_events`, `trading_events`, `operation_requests`, `guardian_settings`, `activity_logs`, scanner runs/results, candidate batches/candidates, analyses, `trading_sessions`, `stock_journeys`, `desk_orders`, and `desk_positions`.

Stock lifecycle: candidate batch → candidate → analysis → stock journey stage/decision → paper or authorized order → position → monitoring/guardian events → exit/P&L. Composite user foreign keys prevent cross-account links; request keys and unique constraints provide idempotency. Do not delete migrations or user-scoped rows during cleanup.

config/database.py owns the engine and session factories and legacy SQLite connections. Keep desk and pipeline metadata separate to preserve existing tables. config/pipeline_database.py registers pipeline models. Keep transaction ownership at the existing workflow boundary. Roll back failures, close sessions and keep account filters on reads and writes. The legacy SQLite account and activity stores remain for existing data.

Desk M2 reuses stock_analyses and its user-scoped request key. A brief fingerprint covers evidence, freshness and configuration. In-flight claims are marked interrupted on a single-worker restart. Scanner metrics link to an assessment by analysisKey. Manual candidates may have no scan result.

PostgreSQL uses session advisory lock 745820917 for the desk worker and transaction lock 745820916 for migration. Use direct PostgreSQL or a session pooler. SQLite retains its file lock. No new tables. See [backup and recovery](../docs/deployment.md).

During a Render overlap only the PostgreSQL lock holder initializes tables and opens desks. The replacement retries every two seconds. SQLite and standalone initialization still reject competing workers.
