"""Explicitly requested standalone preview. Never mounted on the public desk."""
from collections.abc import Callable
from fastapi import APIRouter, Request
from controllers.m2_analysis_controller import AnalysisController
from schemas.m2_analysis_schema import AnalysisResponse, BatchAnalysisResponse


def create_router(service=None, *, can_use_dhan: Callable[[Request], bool] | None = None) -> APIRouter:
    controller = AnalysisController(service, can_use_dhan)
    router = APIRouter(prefix="/m2", tags=["M2 AI Analysis"])
    router.post("/analyze", response_model=AnalysisResponse)(controller.analyze)
    router.post("/analyze/batch", response_model=BatchAnalysisResponse)(controller.analyze_batch)
    router.get("/results/{analysis_id}", response_model=AnalysisResponse)(controller.get_result)
    router.get("/profiles")(controller.profiles)
    return router


from controllers.m2_analysis_controller import manual_analysis
from schemas.m2_analysis_schema import StockAnalysisResult

router = APIRouter(prefix="/api/v1/m2",tags=["Stock analysis"])
router.post("/analysis",response_model=StockAnalysisResult)(manual_analysis)
