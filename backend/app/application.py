"""Single FastAPI composition root for the TradeX modular monolith."""

from __future__ import annotations

import re
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from modules.M6_activity import events
from app.api.v1.router import router as api_v1_router
from modules.M2_tradingagents.analysis.providers import AnalysisProvider
from modules.pipeline.composition import PaperProviderFactories
from modules.pipeline.runtime import module_lifespan
from app.shared.config import settings
from app.shared.logging import bind_log_context, configure_logging, reset_log_context


def create_app(
    *,
    analysis_provider: AnalysisProvider | None = None,
    paper_provider_factories: PaperProviderFactories | None = None,
) -> FastAPI:
    """Create the app and compose lazy services during its single lifespan."""
    app_settings = settings
    configure_logging()

    app = FastAPI(
        title="TradeX API",
        version="3.1.0",
        debug=app_settings.app_debug,
        lifespan=module_lifespan(analysis_provider, paper_provider_factories),
    )
    app.add_middleware(
        SessionMiddleware,
        secret_key=app_settings.session_secret,
        session_cookie="tradex_session",
        same_site="lax",
        https_only=app_settings.app_env.strip().lower() == "production",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[app_settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next: Any):
        supplied = request.headers.get("X-Request-ID", "")
        request_id = supplied if re.fullmatch(r"[A-Za-z0-9._-]{1,128}", supplied) else str(uuid4())
        activity_token = events.install(getattr(request.app.state, "activity_store", None))
        tokens = bind_log_context(request_id=request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            events.restore(activity_token)
            reset_log_context(tokens)

    app.include_router(api_v1_router, prefix=app_settings.api_version_prefix)
    return app


# The public ASGI entry point always serves the authenticated paper desk.
from app.desk.main import app as app
