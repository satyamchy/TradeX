# TradeX

[Real Dhan data and paper testing guide](docs/dhan-test.md) | [Database dictionary](docs/database.md) | [Proposed live controls](docs/live-controls.md)

TradeX runs a React and Vite frontend with a FastAPI backend. The dashboard supports paper trading and read-only Dhan connections.

## Configuration files

| File | Purpose |
| --- | --- |
| [frontend/.env](frontend/.env) | Public API origin and local Vite settings |
| [backend/.env](backend/.env) | Server, database, authentication, owner and trading settings |
| [frontend/.env.example](frontend/.env.example) | Frontend defaults for a new checkout |
| [backend/.env.example](backend/.env.example) | Backend defaults for local development |
| [backend/.env.production.example](backend/.env.production.example) | Backend deployment template |

Both local .env files are ignored by Git. Never put passwords, database URLs, tokens or private keys in the frontend. Vite exposes VITE_ variables in the browser bundle.

## First setup on Windows

Use PowerShell in the project root, the folder containing start.cmd. Install Python 3.11 or 3.12 and Node.js 22.12+ with npm.

~~~powershell
if (!(Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
if (!(Test-Path frontend/.env)) { Copy-Item frontend/.env.example frontend/.env }
if (!(Test-Path backend/.venv/Scripts/python.exe)) { python -m venv backend/.venv }
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-api.txt
npm.cmd --prefix frontend ci
~~~

### Configure the backend

Edit backend/.env before the first run. Keep any existing keys and model settings.

- Set OWNER_USERNAME, OWNER_EMAIL and OWNER_PASSWORD. Choose a unique password of at least 12 characters and at most 72 UTF-8 bytes. Quote values containing a # in the .env file.
- If JWT_SECRET or CREDENTIALS_KEY is empty, generate the missing value with the corresponding command below. Save each result privately. Keep the encryption key stable to retain access to saved Dhan credentials.
- Choose DATABASE_URL before initialization. The default sqlite:///data/accounts.sqlite3 is local. For Supabase, use the session pooler on port 5432, for example postgresql+psycopg://USER:URL_ENCODED_PASSWORD@HOST:5432/postgres?sslmode=require. The app uses SQLAlchemy and Psycopg. DIRECT_URL and the Prisma pgbouncer option are unused.
- DATABASE_URL holds both authentication and trading data. TRADEX_LEDGER is only for the one-time import of historical files. Never run the importer as a normal startup step.
- CHART_CACHE_SYMBOLS and CHART_CACHE_MINUTES cap per-user chart memory. ACTIVITY_RETENTION_DAYS controls operational log retention. See the [data dictionary](docs/database.md).
- Keep TRADING_MODE=paper and LIVE_TRADING_ENABLED=false.

~~~powershell
# JWT_SECRET
backend/.venv/Scripts/python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
# CREDENTIALS_KEY
backend/.venv/Scripts/python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
~~~

### Initialize the database

~~~powershell
cd backend
.venv/Scripts/python.exe -m config.init_db
cd ..
~~~

This command is safe to repeat. It creates the first owner once. Editing the owner variables afterward does not reset the account. After verifying login, remove OWNER_PASSWORD from backend/.env. Change passwords from Profile. Only owners can create accounts through User Management. Each trader connects their own Dhan account in Settings.

## Run both with one command

From the project root, run the following command or double-click start.cmd.

~~~powershell
.\start.cmd
~~~

The launcher builds the frontend and serves it through FastAPI at http://127.0.0.1:8000 by default. Leave VITE_API_ORIGIN empty for this mode. Stop with Ctrl+C before switching to separate development servers.

## Run frontend and backend separately

Open two PowerShell terminals in the project root.

### Terminal 1 - backend

~~~powershell
cd backend
.venv/Scripts/python.exe -m config.run
~~~

The backend reads BACKEND_HOST and BACKEND_PORT from backend/.env. Defaults are 127.0.0.1 and 8000. Use one worker for the trading ledger.

### Terminal 2 - frontend

~~~powershell
cd frontend
npm.cmd run dev
~~~

Open http://localhost:5173 and sign in with the owner username or email and password. Keep both terminals running. Stop each with Ctrl+C.

### Change hosts or ports

| Setting | Default | Effect |
| --- | --- | --- |
| frontend/.env DEV_HOST | localhost | Vite hostname |
| frontend/.env DEV_PORT | 5173 | Vite port |
| frontend/.env DEV_API_TARGET | http://127.0.0.1:8000 | Development proxy for HTTP and WebSockets |
| frontend/.env VITE_API_ORIGIN | empty | Uses the current origin. For separate hosting set the backend HTTPS origin without /api or a trailing slash |
| backend/.env TRUSTED_ORIGINS | Local frontend and backend URLs | Comma-separated browser origins including scheme and port |
| backend/.env TRUSTED_HOSTS | localhost,127.0.0.1 | Accepted hostnames without schemes or ports |
| backend/.env COOKIE_SECURE | false locally | Set true for production HTTPS |

When changing the backend address, update DEV_API_TARGET too. Add the URL you open in the browser to TRUSTED_ORIGINS and its hostname to TRUSTED_HOSTS when using the proxy. Restart servers after .env edits. Rebuild the frontend after changing VITE_API_ORIGIN for a deployed build.

## Local troubleshooting

One TradeX backend serves all users. Each active trading desk has its own background jobs. An OS lock prevents duplicate workers in one installation. Never run another installation against the same database at the same time. Vite can run alongside the backend.

- If the ledger is busy, use the running server or stop it with Ctrl+C in its terminal before restarting. Stop the server before running config.init_db separately. Normal startup runs initialization automatically.
- In PowerShell, use Get-NetTCPConnection -LocalPort 8000 -State Listen to find the listening process ID. Verify the process belongs to TradeX before stopping it. Leave the worker lock file in place.
- Visit http://localhost:5173 to log in. A signed-out GET /api/v1/auth/me returns 401. A 404 there and a 405 on POST /api/v1/auth/login can indicate an outdated server.

## Modules

1. [Accounts, roles, profile and login](docs/modules/01-accounts.md)
2. [Stock scanner, profiles and chart cache](docs/modules/02-scanner.md)
3. [Candidate selection and technical research](docs/modules/03-analysis.md)
4. [Market Watch, signals and backtesting](docs/modules/04-market-and-strategies.md)
5. [Paper trading and limits](docs/modules/05-paper.md)
6. [Dhan books and dashboard](docs/modules/06-dhan.md)
7. [Guardian monitoring and approvals](docs/modules/07-guardian.md)
8. [Activity and performance](docs/modules/08-activity.md)

The dashboard reads and writes 14 tables in one database. See [table purposes, columns, relationships, migration and recovery](docs/database.md). For a first functional test follow the [test matrix and Mermaid workflow](docs/dhan-test.md). All existing order controls simulate execution. [Live execution controls](docs/live-controls.md) describe a future design only.

## Tests and production build

From the project root after installing dependencies, build the frontend first because the backend tests check the served dashboard.

~~~powershell
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend test
cd backend
.venv/Scripts/python.exe -m unittest test_auth test_desk test_guardian test_scanner
~~~

## Deployment

- Vercel uses frontend as the root, npm run build as the build command and dist as the output. Set VITE_API_ORIGIN to the public backend HTTPS origin.
- Render uses backend as the root. Install with pip install -r requirements-api.txt and start with python -m uvicorn main:app --host 0.0.0.0 --port $PORT --workers 1. Startup also runs database initialization.
- Set APP_ENV=production, APP_DEBUG=false and COOKIE_SECURE=true. Configure exact HTTPS frontend origins, backend hostnames and private secrets. Prefer frontend and backend subdomains of the same site for cookie authentication.
- Run one instance and one worker. Stop the local instance before serving the same Supabase database from Render. PostgreSQL stores all desk state. A writable cache directory is needed for instrument lists and the worker lock, but Supabase deployments no longer require a persistent SQLite disk. Do not use an ephemeral SQLite database for deployment.
