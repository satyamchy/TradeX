# Module map

| Area | Responsibility | Main dependencies |
|---|---|---|
| `routes` / `controller` | HTTP routing, validation and request orchestration | FastAPI, schemas, desk state |
| `app/desk` | Authenticated paper desk, market snapshots, scanner, worker and paper ledger | Dhan service, SQLAlchemy, M5/M6 |
| `app/dhan` | Central Dhan registry, HTTP client, auth renewal, history providers and caching | httpx, yfinance (optional), settings |
| `app/command` | Command centre sessions, history, backtests and live-operation policy | desk services, M2/M3/M4 |
| `modules/M1..M6` | Discovery, analysis, execution, monitoring and activity capabilities | pipeline, repositories, broker interfaces |
| `models` / `config` | Schema metadata, migrations, database connection and startup initialization | SQLAlchemy |
| `frontend/src/command` | Manual setup, sessions, quotes, history, monitor and execution UI | React Query, API client |

Workflow: authenticated request → route/controller → desk or command service → cached paper/broker operation → user-scoped persistence → response. Background market polling is intentionally absent; token renewal is the only scheduled exception.

Compatibility modules under `backend/api` re-export `app.api` routes for older imports and are retained because static references and external callers may use them.
