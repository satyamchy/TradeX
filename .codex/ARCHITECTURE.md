# TradeX architecture

TradeX is a Python FastAPI/SQLAlchemy backend and React/Vite frontend. `backend/main.py` is the ASGI entry point and composes the authenticated paper desk in `app/desk/main.py`. The older modular composition root remains available through `app/application.py` for analysis/paper pipeline consumers.

The request path is Routes → Controllers → Services/domain modules → repositories/database → shared utilities. Desk routes live in `backend/routes`; controllers in `backend/controller`; reusable services are under `backend/app/desk`, `app/command`, `app/dhan`, and `modules`. SQLAlchemy metadata and migrations are under `backend/models` and `backend/config`.

The frontend is a Vite React TypeScript command dashboard. It uses explicit user actions for market fetches, cached query state, and explicit stream activation. Live order execution is disabled unless all server-side safeguards authorize it.

Conventions: keep secrets in environment variables, use timezone-aware IST timestamps, preserve user-scoped foreign keys, route broker access through the Dhan service, and update `.codex` documentation when boundaries change.
