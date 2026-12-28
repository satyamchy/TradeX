"""Public ASGI entry point. Optional API profiles never share a router or lifespan."""
from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from config import middleware
from config.settings import ROOT, hosts, origins, settings
from routes import register_desk, register_pipeline

if TYPE_CHECKING:
    from config.pipeline_composition import PaperProviderFactories
    from modules.M2_tradingagents.analysis.providers import AnalysisProvider


def create_app(
    profile: Literal["desk", "pipeline", "m2"] = "desk",
    *,
    analysis_provider: AnalysisProvider | None = None,
    paper_provider_factories: PaperProviderFactories | None = None,
) -> FastAPI:
    """Select exactly one API surface. The public deployment always selects desk."""
    if profile == "pipeline":
        return create_pipeline(analysis_provider, paper_provider_factories)
    if profile == "m2":
        from routes.m2_analysis_routes import create_router
        application = FastAPI()
        application.include_router(create_router())
        return application
    if profile != "desk":
        raise ValueError("Unknown API profile")

    from config.scheduler import lifespan

    application = FastAPI(title="TradeX", lifespan=lifespan, openapi_url=None)
    application.add_exception_handler(RequestValidationError, middleware.invalid)
    application.middleware("http")(middleware.audit)
    application.middleware("http")(middleware.guard)
    application.add_middleware(
        CORSMiddleware, allow_origins=origins, allow_credentials=True,
        allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-TradeX"],
    )
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
    register_desk(application, ROOT.parent / "frontend/dist")
    return application


def create_pipeline(analysis_provider, paper_provider_factories):
    from config.logger import configure_logging
    from config.pipeline_runtime import module_lifespan
    from starlette.middleware.sessions import SessionMiddleware

    configure_logging()
    application = FastAPI(
        title="TradeX API", version="3.1.0", debug=settings.app_debug,
        lifespan=module_lifespan(analysis_provider, paper_provider_factories),
    )
    application.add_middleware(
        SessionMiddleware, secret_key=settings.session_secret, session_cookie="tradex_session",
        same_site="lax", https_only=settings.app_env.strip().lower() == "production",
    )
    application.add_middleware(
        CORSMiddleware, allow_origins=[settings.frontend_origin],
        allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
    )
    application.middleware("http")(middleware.request_context)
    register_pipeline(application, settings.api_version_prefix)
    return application


if __name__ == "__main__":
    from modules.M2_tradingagents.analysis.cli import main

    raise SystemExit(main())
else:
    app = create_app()
