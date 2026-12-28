# TradeX paper deployment

Deploy the public desk only. No production resources were provisioned. Use a private staging environment first. Keep all live switches off. Do not reuse test credentials or expose a broker token in Vite.

## Local run and verification

From the repository root on Windows with Python 3.11 and Node 24 installed, copy backend/.env.example to backend/.env only if the destination does not exist. Fill the owner, JWT and encryption values below. Use an isolated SQLite URL for development. Never point a local smoke run at production. Startup can migrate tables, renew linked sessions and run scheduled work.

- Run `.\start.cmd` to build the dashboard and serve it at http://127.0.0.1:8000. Use `npm --prefix frontend run dev` only for a separate Vite development server.
- Install test dependencies once with `backend\.venv\Scripts\python.exe -m pip install -r tests/backend/requirements-test.txt` and `npm --prefix frontend ci`. Install desktop Chrome in the default Windows location. CI installs Chromium.
- Run `.\run-tests.cmd`. Optional selectors are backend, frontend, api, e2e and quality. Open the printed tests/reports/<run>/index.html. Check failed commands as well as test totals. The suite uses disposable databases, test accounts and provider fixtures. Keep failure traces private because they can include test session cookies.
- Optional Windows integration checks use `backend\.venv\Scripts\python.exe tests/postgres_smoke.py` and `backend\.venv\Scripts\python.exe tests/https_smoke.py`. The first needs PostgreSQL 18 tools (PG_BIN overrides the default Program Files path). It creates a temporary, password-protected loopback cluster. The second uses ports 18768 and 18769, a temporary certificate, local Chrome and two test hostnames mapped to loopback. Only this isolated browser context ignores local certificate errors.
- GitHub Actions already runs the full suite on push and pull request. Do not add production secrets to the test workflow.

## Database and recovery

1. Use a dedicated Supabase PostgreSQL project. Keep the database password in the backend secret manager. Disable the Data API if unused. In Connect, choose the direct connection when IPv6 is reachable, or the **session pooler** on port 5432 for IPv4. Do not use the transaction pooler. The worker holds a session advisory lock. See [Supabase connection modes](https://supabase.com/docs/guides/database/connecting-to-postgres).
2. Copy the project's actual host and username, URL-encode password characters and use TLS. Example session URL is `postgresql+psycopg://postgres.PROJECT_REF:ENCODED_PASSWORD@POOLER_HOST:5432/postgres?sslmode=require`. Use the database login, never an anonymous or service API key. The bootstrap role must own the tables and be able to create and alter tables and indexes, apply RLS and revoke privileges. The server must be able to read its own protected tables.
3. For a new project, provide the owner bootstrap values. From backend/ with production secrets injected run `python -m config.init_db` once while the service is stopped, or let main:app initialize on startup. Startup repeats the idempotent upgrades. Confirm the owner can log in, the tables exist and anon/authenticated have no table privileges. The desktop smoke check simulated Supabase roles locally. It did not migrate any hosted database.
4. DATABASE_URL holds accounts, encrypted broker links, AI settings, sessions, profiles, schedules, scans, research, risk decisions, journeys, approvals, paper balances, orders, positions and activity. The desk does not need a persistent Render disk for these records. Chart cache, in-flight tasks and market caches are transient. Index CSVs under data/ are replaceable. Logs, standalone TradingAgents reports, legacy SQLite stores and JSON pipeline paper ledgers are local files outside this deployment.
5. If retaining an existing PostgreSQL desk, keep its URL and original CREDENTIALS_KEY. Existing users are not replaced by bootstrap values. Switching URLs never copies rows. For an existing unified SQLite desk, keep the original read-only and test a separate data transfer before cutover. The legacy `python -m config.import_desk` importer expects existing matching accounts, original encryption key and per-user legacy files referenced by TRADEX_LEDGER. It is not a unified SQLite-to-PostgreSQL converter. No source database was overwritten.
6. Before upgrading, stop writes and scheduled work. Record the deployed Git revision, encryption key version and row counts. Use a provider snapshot or an encrypted backup of just the dedicated application schema. With libpq connection settings provided securely (not a SQLAlchemy driver URL), run `pg_dump --format=custom --schema=public --no-owner --file=tradex-before.dump`. Verify with `pg_restore --list tradex-before.dump`. Protect backups and the original encryption key separately.
7. Rehearse restoring to a separate empty staging database with `pg_restore --exit-on-error --single-transaction --no-owner --no-privileges --dbname=STAGING_DB tradex-before.dump`. Restrict API access before restore. Run initialization, verify privileges, account isolation, balances, open positions, event counts and pending operations. For rollback stop the new worker, restore the previous revision and compatible database or verified restored copy, restore original keys and recheck pending orders before allowing writes. Never replay uncertain orders.

## Render backend

Use a Python web service from the repository root with Root Directory set to **backend**. Select a single instance and one worker. No separate scheduler, cron service or public pipeline mount is required. Set automatic deploys off for controlled cutovers. On Render with PostgreSQL the replacement serves liveness and account sessions while it waits for the old worker to release the lock. Desk requests return 503 with Retry-After: 2 during this interval. Wait for "TradeX desk worker active" and authenticated health 200. If waiting persists, check for a local process or another service using the same database. Stop that process gracefully before retrying. Never force-release a live lock. A sleeping service cannot run schedules while asleep.

| Setting | Value |
|---|---|
| Runtime | Python 3.11, set PYTHON_VERSION=3.11.14. Local tests used 3.11.5 |
| Build | `python -m pip install -r requirements-api.txt` |
| Start | `python -m uvicorn main:app --host 0.0.0.0 --port $PORT --workers 1` |
| Health check | Set the HTTP health check path to / for a direct 200 after ASGI startup. GET and HEAD are supported. Backend-only GET / and GET /scanner return the same JSON status without redirects. Authenticated /api/v1/health must return ready true and execution PAPER. An anonymous 401 there is expected |
| Network | HTTPS and WSS on the same Render service. Configure api.example.com and replace example names everywhere |

Render accepts a 3xx liveness response. The redirect does not prove database health. See [health checks](https://render.com/docs/health-checks), [port binding](https://render.com/docs/web-services) and [Python versions](https://render.com/docs/python-version).

### Server environment

The values below are for the public desk. Use Render environment secrets, never commit a populated .env file. Blank optional credentials stay unset. See backend/.env.example and backend/.env.production.example.

| Variable | Requirement and purpose | Development | Production or source |
|---|---|---|---|
| APP_ENV | Required production validation | development | production |
| APP_DEBUG | Disable debug responses | false | false |
| DATABASE_URL | Required SQLAlchemy connection | sqlite:///data/accounts.sqlite3 | Supabase session URL above |
| JWT_SECRET | Required session signing, at least 32 random bytes | unique local secret | generate a separate value with Python secrets.token_hex(48) |
| CREDENTIALS_KEY | Required encrypted credential storage | unique local Fernet key | cryptography.fernet.Fernet.generate_key().decode() once, preserve for restores |
| OWNER_USERNAME | First bootstrap only, 3-64 allowed username characters | local_owner | chosen private administrator name |
| OWNER_EMAIL | First bootstrap only | owner@example.test | administrator email |
| OWNER_PASSWORD | First bootstrap only, 12 characters minimum and up to 72 UTF-8 bytes | unique test password | password manager generated, remove bootstrap secrets after provisioning |
| COOKIE_SECURE | Required for production __Host-tradex cookies | false on HTTP | true |
| TRUSTED_ORIGINS | Exact browser origins for CORS, mutations and sockets, no trailing slash. Production can explicitly include the four local origins shown here for development. Remote origins require HTTPS | http://localhost:5173,http://localhost:8000,http://127.0.0.1:8000,http://127.0.0.1:5173 | https://trade-x-sable-ten.vercel.app |
| TRUSTED_HOSTS | Backend hostnames only. Render adds RENDER_EXTERNAL_HOSTNAME and loopback automatically. Include all verified custom backend domains | localhost,127.0.0.1 | api.example.com,SERVICE.onrender.com |
| BACKEND_HOST / BACKEND_PORT | Local config.run binding only | 127.0.0.1 / 8000 | overridden by Uvicorn and Render PORT |
| TRADING_MODE / LIVE_TRADING_ENABLED / DHAN_LIVE_READY | Explicit paper safety settings | paper / false / false | paper / false / false |
| LEGACY_PAPER_AUTOMATION | Optional pipeline flag | false | false |
| DHAN_M4_AUTHORIZED_DATE | Same-day live permission | unset | leave unset |
| CHART_CACHE_SYMBOLS / CHART_CACHE_MINUTES | Optional per-user chart retention | 500 / 60 | 500 / 60 |
| ACTIVITY_RETENTION_DAYS | Optional event retention | 90 | 90 |
| GUARDIAN_BROKERAGE_BPS / GUARDIAN_TAX_BPS / GUARDIAN_CHARGES_BPS / GUARDIAN_FIXED_INR | Optional simulated fee assumptions | 3 / 10 / 2 / 0 | same unless verified against applicable charges |
| GUARDIAN_OLLAMA_MODEL | Optional local inference | unset | unset |
| DHAN_OWNER_USERNAME / DHAN_CLIENT_ID / DHAN_ACCESS_TOKEN | Optional owner-bound import via Settings | unset | prefer per-user encrypted Settings. Otherwise owner login, Dhan client ID and token from Dhan |
| DHAN_WEB_TOKEN / DHAN_ALLOW_TOTP | Optional renewal behavior | false / false | false / false. Do not enable renewal for a read-only smoke test |
| DHAN_PIN / DHAN_TOTP_SECRET | Optional broker regeneration secrets | unset | unset |
| TRADEX_LEDGER | Legacy local import path | data/desk.sqlite3 | unset |

The public research desk uses per-account provider settings. OPENAI_API_KEY, GROQ_API_KEY, GOOGLE_API_KEY, M2_* preview configuration, SESSION_SECRET, FRONTEND_ORIGIN, API_VERSION_PREFIX, APP_NAME, DATABASE_PATH, ADMIN_USERNAME, ADMIN_PASSWORD, INSTRUMENT_MASTER_PATH, ANALYSIS_QUICK_PROVIDER, ANALYSIS_QUICK_MODEL, ANALYSIS_DEEP_PROVIDER, ANALYSIS_DEEP_MODEL, GROQ_MODEL, TRADINGAGENTS_DATA_DIR, PAPER_STARTING_BALANCE_INR, PAPER_LEDGER_PATH, PAPER_LEDGER_DIR, MAX_POSITIONS, CAPITAL_PER_TRADE_PCT, CASH_RESERVE_PCT, TAKE_PROFIT_PCT, STOP_LOSS_PCT, MAX_DAILY_LOSS_INR, CYCLE_INTERVAL_SECONDS and SCREENER_LIMIT are not required to launch the public desk. Leave optional standalone and pipeline settings at their defaults. Never send keys or database URLs to Vite.

## Vercel frontend

Choose the same GitHub repository and production revision, Root Directory **frontend**, Vite preset, Node 24.x, install `npm ci`, build `npm run build`, output `dist`. Configure the custom hostname desk.example.com. The application uses hash routes such as /#/scanner. The server sees / on refresh, so no SPA rewrite or vercel.json is needed.

| Variable | Purpose | Development | Production |
|---|---|---|---|
| VITE_API_ORIGIN | Public API origin baked into the build | empty for proxy or combined hosting | https://api.example.com without /api/v1. Rebuild when changed |
| DEV_HOST | Vite development host | localhost | unset |
| DEV_PORT | Vite development port | 5173 | unset |
| DEV_API_TARGET | Vite HTTP and WebSocket proxy target | http://127.0.0.1:8000 | unset |

The client derives wss://api.example.com/api/v1/events from the HTTPS origin. It sends credentials and X-TradeX on writes. Use HTTPS sibling subdomains of the same registered domain to avoid third-party cookie blocking. Separate vercel.app and onrender.com domains are cross-site and browser-dependent. Keep previews off the production allowlist. No cookie domain override. See [Vercel Vite deployment](https://vercel.com/docs/frameworks/frontend/vite).

## Hosted acceptance checklist

1. Confirm a single backend worker, database migration and expected PostgreSQL tables. Check GET / and GET /scanner return 200 on the API deployment and anonymous /api/v1/health returns 401. Confirm the production frontend contacts the correct HTTPS API.
2. Sign in as the owner on the Vercel domain. Inspect the HttpOnly Secure SameSite=None cookie, authenticated health, WSS updates, reload and Fetch existing session. Reject a mutation from an untrusted origin. Sign out and verify session invalidation.
3. Test a disposable trader and viewer. Verify restrictions, no cross-account reads and no credentials in responses, logs or browser assets.
4. In PAPER only, save a test scanner profile, run technical research, verify per-stock output and the M3 decision. Use DEMO to exercise approval, simulated entry, monitoring, rejected loss, explicitly approved simulated exit, fees and journey. Clear test schedules.
5. Recheck a read-only Dhan connection only with an authorized valid token. Test funds, holdings, positions, historical data and books without submitting an order. Do not infer broker readiness from a Yahoo quote.
6. Stop the service safely, restart the single worker and verify preserved account, schedule, position and history. Check that an already-used approval cannot execute again. If any gate fails, keep access restricted and follow rollback above.
