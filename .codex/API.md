# API map

Authenticated GET `/api/v1/command/paper-log?day=YYYY-MM-DD` returns the caller's paper autopilot events in chronological order for one IST date. The dashboard downloads this response locally as JSON. Viewer access is denied. It does not contact a broker or language model.

Public `GET /ping` returns HTTP 200 with `{"service":"TradeX","status":"ok"}` for process liveness. It requires no session and performs no database or broker calls. It does not check worker readiness.

Authenticated POST `/api/v1/command` accepts action `Autopilot` with a new UUID key and Automatic PAPER setup for 1–12 NSE symbols. LIVE, DEMO and live consent are rejected. The command snapshot includes optional `autopilot` status. Use existing Pause, Resume, Stop, Emergency and approval commands. Manual advance is unavailable for scheduled sessions. This opt-in is an exception to manual-only reads.

The public ASGI app is `backend/main.py` and serves `main:app`. Desk endpoints include `/api/v1/health`, authenticated auth/user/broker/trading/command routes, `/api/v1/broker/refresh`, `/api/v1/monitor/refresh`, and the websocket route defined by the desk router. The command routes cover command execution, history, backtests and sessions. Market data is manual-only and responses identify cache timestamp and provider.

The modular API composition in `main.py` mounts `routes.route_pipeline`, which aggregates authentication, account, users, events, screener, stock selection, paper trading, analysis jobs and optional automation/manual-order routes.

Authentication uses signed session cookies and server-side account records. Broker credentials are never returned to the frontend. M4 supplies the SDK gateways and DhanAPI read transport. Its Account service owns token status, encrypted metadata, renewal locking and optional TOTP regeneration. Live execution additionally requires server-side environment authorization and a same-day explicit authorization marker.

The complete Dhan endpoint registry, parameters, response notes, rate limits and provider policy is maintained in `.codex/DHAN_API.md`.

Desk Guardian, activity and refresh routes use routes/route_trading.py. Market and paper routes use routes/route_paper.py. Both delegate to controllers/trading_controller.py. The modular application registers seven reads in routes/route_activity.py through controllers/activity_controller.py. Each application preserves its own activity response shape.


routes/__init__.py registers desk and pipeline independently. route_trading includes the desk subrouters. The desk exposes 61 documented operations across 52 paths, the hidden scanner page and /api/v1/events WebSocket. Static files are mounted last. The pipeline profile has 33 default operations on 31 paths. Its extra paper routes require legacy_paper_automation. The standalone m2 preview has four operations. Never mount optional profiles under desk. Preserve generated Command component names for API clients.

Existing scanner endpoints accept optional news, sector, allocation, priorities and scheduleAt fields. Ranked rows include discovery evidence. Only saved profiles activate schedules.

POST /api/v1/m2/analysis accepts symbol plus optional analysis_mode, horizon, provider and minutes on an authenticated desk with X-TradeX local. Returns StockAnalysisResult. POST /api/v1/scanner/forward-to-analysis retains id and symbols and accepts an optional analysis_mode override. Legacy STRATEGY_ONLY settings use TECHNICAL.

Use GET / for deployment liveness. It returns HTTP 200 with service and status JSON on backend-only deployments and serves the dashboard when bundled. HEAD / returns an empty 200. Render adds its exact external hostname and loopback to the trusted hosts. Configure verified custom domains in TRUSTED_HOSTS. GET /scanner returns the same 200 JSON on backend-only deployments and redirects to /#/scanner only when the dashboard is bundled. GET /api/v1/health requires a signed session. The dashboard derives the WebSocket origin from the same configured API host.

During Render takeover, login and self-service session routes remain available. Other authenticated desk requests return 503 with Retry-After 2 until activation. The WebSocket refuses standby connections.
