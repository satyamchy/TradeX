# TradeX architecture

The desk lease owns one paper autopilot worker per active desk. It checks persisted Command Center state and only schedules market reads for an opted-in NSE paper session. Stop drains in-flight work before releasing the lease. See [Trading flow](TRADING_FLOW.md).

Run .\.venv\Scripts\python.exe -m config.run from backend/. The React/Vite client calls main:app. main.py owns FastAPI construction, middleware registration and lifespan selection. routes.register_desk registers the API and mounts frontend/dist when bundled. create_app selects one isolated profile. Only desk is public.

Follow routes/route_<area>.py to controllers/<area>_controller.py to modules/M1 through M6 and models/. Keep HTTP binding in routes, orchestration in controllers, Pydantic validation in schemas/<area>_schema.py and ORM declarations and queries in models. Group shared pure helpers in utils. Keep settings, authentication, database factories, middleware and scheduler wiring in config. Only config/settings.py loads dotenv. Keep upgrades in migrations and the existing initialization tools.

Use snake_case files and functions, PascalCase classes and explicit imports. Jobs reuse services directly. Services must never import HTTP controllers. Preserve user scoping, IST timestamps, signed authentication and transaction boundaries. Keep secrets out of logs. Verify boundaries with tests/backend/test_architecture.py and compare generated OpenAPI after route changes.

The frontend is a Vite React TypeScript command dashboard. It uses explicit user actions for market fetches, cached query state, and explicit stream activation. Live order execution is disabled unless all server-side safeguards authorize it.

Conventions: keep secrets in environment variables, use timezone-aware IST timestamps, preserve user-scoped foreign keys, route broker access through the Dhan service, and update `.codex` documentation when boundaries change.

The trading controller coordinates M4 book refresh, M5 Guardian synchronization and M6 reporting. It runs desk strategy evaluation and passes completed results to M6. Modular activity controllers validate account and date filters before querying M6. See [Dhan integration](DHAN_API.md).

See the [module entry points](MODULES.md#debugging-entry-points). All modules may use models for persistence and M6 for reporting. M6 must remain independent of M1 through M5. Keep Dhan access in M4 and call services directly from scheduled work. tests/backend/test_architecture.py checks the entry functions, misplaced schema and route files, declaration ownership and dependencies with positive and negative examples.

M1 routes and controllers use m1_ prefixes. Desk discovery schemas live in schemas/m1_discovery_schema.py.

Dedicated analysis and decision HTTP files and schemas use m2_ and m3_ prefixes. Shared desk routers remain aggregators. Desk assessment uses direct service calls and preserves the separate TradingAgents preview.

Deploy one main:app process with requirements-api.txt. The optional pipeline session middleware is imported only when selected. [Production configuration](../docs/deployment.md).

The desk lifespan in config/scheduler.py permits a Render PostgreSQL standby to serve liveness and authentication. Only the lock holder runs desk initialization and schedules. Shutdown drains desks before releasing ownership.
