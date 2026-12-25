# API map

The public ASGI app is `backend/main.py` and serves `app.desk.main:app`. Desk endpoints include `/api/v1/health`, authenticated auth/user/broker/trading/command routes, `/api/v1/broker/refresh`, `/api/v1/monitor/refresh`, and the websocket route defined by the desk router. The command routes cover command execution, history, backtests and sessions. Market data is manual-only and responses identify cache timestamp and provider.

The modular API composition in `app/application.py` mounts `app.api.v1.router`, which aggregates authentication, account, users, events, screener, stock selection, paper trading, analysis jobs and optional automation/manual-order routes.

Authentication uses signed session cookies and server-side account records. Broker credentials are never returned to the frontend. Dhan calls are centralized in `app.dhan.service.DhanAPI`; `app.dhan.auth.Account` owns token status, encrypted metadata, renewal locking and optional TOTP regeneration. Live execution additionally requires server-side environment authorization and a same-day explicit authorization marker.

The complete Dhan endpoint registry, parameters, response notes, rate limits and provider policy is maintained in `.codex/DHAN_API.md`.
