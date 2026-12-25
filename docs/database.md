# TradeX database reference

[Start here](../README.md) / [End-to-end testing](dhan-test.md)

The running desk uses one SQLAlchemy database selected by DATABASE_URL. Supabase PostgreSQL is the configured target. The default SQLite example is for isolated local development. The legacy trading files are no longer opened by the running dashboard. A single application instance owns monitoring and the in-memory caches. Do not run a local desk and a hosted desk simultaneously against the same database.

## How to read the schema

The SQLAlchemy definitions live in backend/models/accounts.py and backend/models/trading.py. Use config/init_db.py to create missing tables. In Supabase, FastAPI connects as the backend database role. Row level security is enabled and direct grants to public, anon and authenticated are revoked. TradeX authorizes each request on the server and filters by its authenticated user. A privileged database connection can bypass RLS, so the application filters remain essential.

All active desk tables have **created_at** and **updated_at**, timezone-aware timestamps in PostgreSQL. ORM updates and desk upserts maintain updated_at. Raw SQL edits have no automatic update trigger. Old rows without recorded times use their import time. Preserve the original payload time, where present, for historical display.

Trading tables except stock_journeys have **id** (varchar 64 primary key, generated UUID text or preserved source identifier) and **user_id** (varchar 32, indexed foreign key to users.id). Stock journeys use journey_id as the primary key. A composite reference includes the owner to prevent cross-account links. JSON below means JSONB on PostgreSQL. IDs are identifiers, never access credentials.

~~~mermaid
erDiagram
    users ||--o{ sessions : signs_in
    users ||--|| user_settings : owns
    users ||--o| ai_providers : configures
    users ||--o{ trading_sessions : runs
    trading_sessions ||--o{ stock_journeys : tracks
    stock_journeys ||--o{ desk_orders : submits
    stock_journeys ||--o| desk_positions : opens
    users o|--o{ users : permits_dashboard
    users ||--o{ paper_wallets : simulates
    users ||--o{ guardian_settings : configures
    users ||--o{ trading_events : records
    paper_wallets o|--o{ trading_events : posts
    users ||--o{ operation_requests : deduplicates
    users ||--o{ activity_logs : audits
    users ||--o{ scanner_runs : starts
    scanner_runs ||--o{ scanner_results : ranks
    users ||--o{ candidate_batches : submits
    candidate_batches ||--o{ stock_candidates : validates
    scanner_results o|--o| stock_candidates : supplies
    stock_candidates ||--o{ stock_analyses : produces
~~~

## Account tables

### users

Login identity and optional read-only access grant. **id** is a 32-character UUID string. **username** and **email** are unique normalized login names. **password_hash** is a bcrypt digest. **role** is OWNER, TRADER or VIEWER. **active** controls access. **legacy** identifies the bootstrap owner for initial data assignment. **dashboard_id** is a nullable reference to another users.id whose paper summary a viewer may read. All account tables also have the two common timestamps.

### sessions

One revocable login per row. **id** is the signed JWT's 32-character session identifier. **user_id** identifies the account. **expires** is the UTC Unix expiration time in seconds. Logout removes a session. Password and permission changes revoke outstanding sessions. Session identifiers and tokens should never be included in shared screenshots.

### user_settings

One row per user holds the trading, buying, selling and ai_analysis controls. Preferences JSON stores scanner profiles, wallet risk settings, command defaults, daily counters, strategies, schedules and notification preferences. Telegram tokens are encrypted. One optional Dhan connection per user. **user_id** is both primary key and foreign key to users.id. **client** and **token** are Fernet ciphertext. **client_hash** and **token_hash** are unique 64-character SHA-256 fingerprints used to reject duplicate ownership. Never expose these fields through browser APIs. Keep CREDENTIALS_KEY separate from backups.

### ai_providers

One row per configured user. State JSON maps provider names to model, budget, encrypted secret and inference settings and records the default selection.

### Command sessions and journeys

| Table | Fields and purpose |
| --- | --- |
| trading_sessions | kind distinguishes SCAN, WALLET, PAPER and LIVE. State JSON stores command configuration, current stage, approvals, aggregate metrics and recent display data. |
| stock_journeys | journey_id identifies one opportunity. user_id and session_id scope it. stock_id identifies the same instrument across scans. symbol, stage, decision, score, reason, entry, exit and pnl support inspection. order_ids and events are lists. Each event stores its own timestamp and evidence. |
| desk_orders | id is the internal order reference. journey_id, status and details retain the intent and any broker reference and fill. |
| desk_positions | One state document per journey_id with confirmed exposure or closure. |
| journey_links | Retains the previous symbol and parent-child trace mapping for the original timeline. |
| research_events | Discovery, analysis, strategy and other research events used by the original timeline. |

See [migration and operating limits](command-center.md). Legacy user_broker_accounts, scanner_profiles and desk_preferences remain untouched on upgraded installations.

## Simulation, monitoring and audit

| Table | Additional columns | Purpose and constraints |
| --- | --- | --- |
| paper_wallets | name (text), state (JSON) | Unique name within user. DEMO or NSE. State includes symbol, cash, mode, current position, mark, last processed bar, replay cursor. Financial state uses decimal strings. |
| trading_events | source, wallet, position_ref, action, symbol (text), quantity (integer), price and pnl (numeric), details (JSON) | Append-only history. Source paper records simulated fills and decisions. Source guardian records monitoring events. Wallet is nullable for Guardian, otherwise links to that user's wallet name. Position reference ties a chain of actions together. Details holds event-specific data and formatting information. |
| operation_requests | operation, request_key (text) | Unique user, operation and request key. Groups paper and guardian idempotency checks. Recording a key and applying its change share the transaction. Never purge keys to make a failed trade appear successful. |
| guardian_settings | position_ref (text), state (JSON) | One state per user and position. State includes rule configuration, version, latest analysis, approvals, high-water mark and simulated quantity sold. |
| activity_logs | details (JSON) | Per-user operational record. Includes action, time, module and applicable request status, timing, scan or trace identifiers. Not the authoritative fill history. |

## Scanning and research

| Table | Additional columns | Purpose and constraints |
| --- | --- | --- |
| scanner_runs | status (text), details (JSON) | One scan, its progress, configuration, start and finish times, counters and reasons. Restart marks interrupted runs. |
| scanner_results | scan_id (FK), symbol (text), ordinal (integer), metrics (JSON) | One row per scan and symbol. Ordinal preserves result order. Metrics include indicator values, timestamps, score, reasons and analysis delivery state. Candles and report bodies are excluded. |
| candidate_batches | details (JSON) | Submission mode, exchange, horizon, symbols, status and any imported validation rejections. |
| stock_candidates | batch_id (FK), result_id (nullable FK), instrument (JSON), input_delta (JSON) | Links to a batch and at most one result per candidate. Each scanner result has at most one candidate. Instrument records resolved security identifiers. Input delta keeps legacy fields that differed from stored metrics. |
| stock_analyses | candidate_id (FK), request_key, status, provider (text), configuration, result (JSON), error_message (text), attempts (integer), started_at and completed_at (timestamps) | One record per user and request key. Configuration identifies the technical profile. Result contains the report ID, direction, provider and sections. Failure details, attempts and execution timestamps stay with that run. |

## Conversion and retention

| Previous SQLite tables | Destination |
| --- | --- |
| wallets | paper_wallets |
| events, guardian_events | trading_events, separated by source |
| requests, guardian_commands | operation_requests, separated by operation |
| guardian | guardian_settings |
| audit | activity_logs |
| screens, screen_rows, screen_profiles | scanner_runs, scanner_results, user_settings.preferences.profiles respectively |
| candidate_batches | candidate_batches |
| screen_inputs, stock_candidates | stock_candidates with a scanner result reference and input delta |
| analysis_jobs, analysis_runs | stock_analyses |

The former ledger_owner helper verifies the source owner. It is unnecessary in the new runtime. The three auxiliary activity tables were empty at cutover and are preserved in the backup. No auxiliary SQLite writer runs in the desk. The original scanner candles, raw job request envelopes and provider artifacts remain in the local backup, outside the active tables. The dashboard joins analysis reports instead of duplicating them in scanner_results.

CHART_CACHE_SYMBOLS bounds compressed chart entries per desk, default 500. CHART_CACHE_MINUTES defaults to 60. Eviction is checked on insert and access. Either setting at zero disables new chart caching. A restart clears the cache. ACTIVITY_RETENTION_DAYS defaults to 90 and applies to activity_logs only. A zero value disables age-based log cleanup. Scanner runs, financial events and duplicate-prevention keys are retained.

## Safe inspection

Run these read-only queries in the private Supabase SQL editor. Do not publish the results or expose database access through Vite.

~~~sql
SELECT tablename, rowsecurity FROM pg_tables
WHERE schemaname = 'public' ORDER BY tablename;

SELECT status, count(*) FROM scanner_runs GROUP BY status;
SELECT count(*) AS stored_results FROM scanner_results;
SELECT status, count(*) FROM stock_analyses GROUP BY status;
SELECT source, count(*) FROM trading_events GROUP BY source;

SELECT count(*) AS orphan_candidates
FROM stock_candidates c LEFT JOIN scanner_results r
ON r.id = c.result_id AND r.user_id = c.user_id
WHERE c.result_id IS NOT NULL AND r.id IS NULL;
~~~

Expect 14 application tables, row security enabled on Supabase and zero orphan candidates. Counts can change as the dashboard is used.

## Backup and recovery

The offline importer is backend/config/import_desk.py. It copies each source SQLite database with SQLite backup, checks integrity, encrypts the account export with Fernet, checks source ownership, then checks counts and representative field sets inside one SQL transaction. Existing trading rows stop a reimport. Do not invoke it as a regular startup command.

For the completed migration, keep the verified folder under backend/data/backups private. The account export requires the matching CREDENTIALS_KEY. SQLite backup files contain private account history and must be secured separately. A cutover backup cannot recover later activity. Schedule independent PostgreSQL backups for ongoing use.

If rollback is necessary, stop the backend first, preserve the current PostgreSQL state, restore the original code and copies of the matching ledger and activity files in an isolated workspace, and verify user IDs before enabling access. Do not overwrite a live database with an old snapshot. Reconcile activity since cutover before switching back.
