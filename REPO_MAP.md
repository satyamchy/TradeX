# TradeX repository map

See [paper advisory fallback](backend/modules/M2_tradingagents/analysis/paper_advice.py) for ordered AI attempts and output validation, and [trading flow](.codex/TRADING_FLOW.md) for paper candle fallback.

The [Paper logs page](frontend/src/command/PaperLogs.tsx) filters daily audit events in the browser. See [deployment readiness and log review](docs/PAPER-AUTOPILOT-LOGS.md).

Paper autopilot diagnostics use [AgentHealth](frontend/src/command/AgentHealth.tsx) and [session audit queries](backend/models/trading_session.py). See the [log review guide](docs/PAPER-AUTOPILOT-LOGS.md) for the daily JSON download and analysis prompt.

For recurring NSE paper trading see [autopilot](backend/modules/M3_decision_engine/session/autopilot.py), [desk scheduler](backend/config/scheduler.py), [Command Center](frontend/src/command/CommandCenter.tsx) and [offline tests](tests/backend/test_autopilot.py).

TradeX is a paper-first trading desk. Start with [contributor instructions](AGENTS.md), [architecture](.codex/ARCHITECTURE.md) and [module entry functions](.codex/MODULES.md).

| Location | Where to start |
|---|---|
| [frontend/src](frontend/src) | main.tsx mounts React 19. App.tsx, routes, hooks, services and TanStack Query manage the TypeScript dashboard. Vite, Tailwind and lightweight-charts support the UI. |
| [backend/main.py](backend/main.py) | FastAPI root. Follow routes, controllers, Pydantic schemas and modules. See [API](.codex/API.md). |
| [backend/config](backend/config) | settings, signed session auth, permissions, database factories, worker and scheduler. Check server account and role before user-scoped access. |
| [backend/modules](backend/modules) | M1 selection, M2 advisory research, M3 decisions and authorization, M4 broker and paper execution, M5 Guardian monitoring, M6 activity and performance. |
| [backend/models](backend/models) | SQLAlchemy accounts.py and trading.py. SQLite and PostgreSQL. Upgrades in [desk.py](backend/migrations/desk.py). |
| [tests](tests) | regression.py drives pytest, Vitest and browser checks. Generated results live under tests/reports. |
| [.github](.github) and [.cursor](.cursor) | Issue forms, PR template, CI, project rules, commands and role prompts. |
| [agent-framework](agent-framework) | Local Python automation. [docs](docs) contains operator procedures and .codex contains engineering references. |

## Change paths

Use [direct development and testing](docs/DEVELOPMENT.md) by default for small scoped tasks. Features and major architecture changes follow the [managed contract](agent-framework/CONTRACT.md).

For UI refresh bugs trace Paper.tsx through hooks and services to account-scoped query invalidation. For endpoints start at routes and update schema, controller, owning module, OpenAPI checks and [.codex/API.md](.codex/API.md). For persistence review [database boundaries](.codex/DATABASE.md) before model and migration changes. For trading consult [flow](.codex/TRADING_FLOW.md) and [Dhan](.codex/DHAN_API.md) first.

## Local commands and settings

From backend run .venv/Scripts/python.exe -m config.run. From frontend use npm ci, npm run dev and npm run build. From root run run-tests.cmd or [targeted tests](docs/TESTING.md). See [development](docs/DEVELOPMENT.md) and [paper deployment](docs/deployment.md).

Settings include APP_ENV, BACKEND_HOST, BACKEND_PORT, DATABASE_PATH, DATABASE_URL, JWT_SECRET, CREDENTIALS_KEY, OWNER_USERNAME, OWNER_PASSWORD, COOKIE_SECURE, TRUSTED_ORIGINS, TRADING_MODE, LIVE_TRADING_ENABLED, DHAN_LIVE_READY, DHAN_CLIENT_ID, DHAN_ACCESS_TOKEN, M2_LLM_PROVIDER, OPENAI_API_KEY, VITE_API_ORIGIN, DEV_HOST, DEV_PORT and DEV_API_TARGET. Consult backend/.env.example and frontend/.env.example locally for the full lists. Keep values private.

Update this map when paths, command names, settings or ownership change. Record confirmed decisions with evidence in [DECISIONS](docs/DECISIONS.md).
