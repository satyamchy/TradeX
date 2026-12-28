"""Public ASGI entry point. Optional API profiles never share a router or lifespan."""
from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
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
    if profile == "desk":
        from config.scheduler import lifespan
        options = dict(title="TradeX", lifespan=lifespan, openapi_url=None)
    elif profile == "pipeline":
        from config.logger import configure_logging
        from config.pipeline_runtime import module_lifespan
        configure_logging()
        options = dict(title="TradeX API", version="3.1.0", debug=settings.app_debug,
                       lifespan=module_lifespan(analysis_provider, paper_provider_factories))
    elif profile == "m2":
        options = {}
    else:
        raise ValueError("Unknown API profile")

    application = FastAPI(**options)
    if profile == "desk":
        application.add_exception_handler(RequestValidationError, middleware.invalid)
        application.middleware("http")(middleware.audit)
        application.middleware("http")(middleware.guard)
        application.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True,
                                   allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-TradeX"])
        application.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
        register_desk(application)
        preserve_command_names(application)
        dist = ROOT.parent / "frontend/dist"
        if (dist / "index.html").is_file():
            application.mount("/", StaticFiles(directory=dist, html=True))
        else:
            from routes.route_dashboard import backend_only
            application.include_router(backend_only)
    elif profile == "pipeline":
        from starlette.middleware.sessions import SessionMiddleware
        application.add_middleware(SessionMiddleware, secret_key=settings.session_secret,
                                   session_cookie="tradex_session", same_site="lax",
                                   https_only=settings.app_env.strip().lower() == "production")
        application.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_origin],
                                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
        application.middleware("http")(middleware.request_context)
        register_pipeline(application, settings.api_version_prefix)
    else:
        from routes.m2_analysis_routes import create_router
        application.include_router(create_router())
    return application


def preserve_command_names(app):
    """Keep generated client references stable after moving three Command schemas."""
    generate = app.openapi
    aliases = {
        "schemas__m3_command_schema__Command": "app__command__schemas__Command",
        "schemas__guardian_schema__Command": "modules__M5_position_monitoring__agents__position_guardian__schemas__Command",
        "schemas__trading_schema__Command": "routes__route_paper__Command",
    }

    def openapi():
        spec = generate()
        components = spec["components"]["schemas"]
        for key, original in aliases.items():
            if key in components:
                components[original] = components.pop(key)
        for path in ("command", "guardian", "paper"):
            body = spec["paths"]["/api/v1/" + path]["post"]["requestBody"]
            schema = body["content"]["application/json"]["schema"]
            key = schema["$ref"].split("/")[-1]
            if key in aliases:
                schema["$ref"] = "#/components/schemas/" + aliases[key]
        return spec

    app.openapi = openapi


if __name__ == "__main__":
    from modules.M2_tradingagents.analysis.cli import main

    raise SystemExit(main())
else:
    app = create_app()
