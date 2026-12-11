"""Optional FastAPI router. In the main app:

    from modules.M2_tradingagents.router import create_router
    app.include_router(create_router())

NOTE: an analysis takes minutes, so these endpoints wait for the result. Raise your
server / client timeouts, or call the service from a background task.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, HTTPException, Request

from .profiles import PROFILES
from .schemas import AnalysisRequest, AnalysisResponse, BatchAnalysisRequest, BatchAnalysisResponse
from .service import TradingAgentsService


def create_router(
    service: TradingAgentsService | None = None,
    *,
    can_use_dhan: Callable[[Request], bool] | None = None,
) -> APIRouter:
    """``can_use_dhan`` is your role check, e.g. ``lambda req: "trader" in get_roles(req)``.

    Given: a caller who is not allowed gets 403 if they explicitly ask for Dhan prices, and is
    forced onto Yahoo when they do not say. Without it, only the M2_DHAN_* env settings decide.
    """
    router = APIRouter(prefix="/m2", tags=["M2 AI Analysis"])
    holder = {"service": service}

    def apply_role(payload, http_request: Request):
        if can_use_dhan is None or can_use_dhan(http_request):
            return payload
        if payload.use_dhan is True:
            raise HTTPException(status_code=403, detail="Your role may not use Dhan market data")
        return payload.model_copy(update={"use_dhan": False})

    def svc() -> TradingAgentsService:
        if holder["service"] is None:
            holder["service"] = TradingAgentsService()
        return holder["service"]

    # Plain ``def`` endpoints: FastAPI runs them in its thread pool, so the event loop stays free.
    @router.post("/analyze", response_model=AnalysisResponse)
    def analyze(request: AnalysisRequest, http_request: Request):
        return svc().analyze(apply_role(request, http_request))

    @router.post("/analyze/batch", response_model=BatchAnalysisResponse)
    def analyze_batch(request: BatchAnalysisRequest, http_request: Request):
        return svc().analyze_many(apply_role(request, http_request))

    @router.get("/results/{analysis_id}", response_model=AnalysisResponse)
    def get_result(analysis_id: str):
        result = svc().get_result(analysis_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Analysis not found")
        return result

    @router.get("/profiles")
    def profiles():
        return [{"name": p.name, "analysts": list(p.analysts), "debate_rounds": p.debate_rounds,
                 "risk_rounds": p.risk_rounds, "max_tool_rounds": p.max_tool_rounds,
                 "description": p.description} for p in PROFILES.values()]

    return router
