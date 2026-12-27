"""Optional analysis preview. Each router owns one lazily initialized service."""
from collections.abc import Callable
from fastapi import HTTPException, Request

from config.analysis_profiles import PROFILES
from schemas.m2_analysis_schema import AnalysisRequest, BatchAnalysisRequest
from modules.M2_tradingagents.service import TradingAgentsService


class AnalysisController:
    def __init__(self, service: TradingAgentsService | None, can_use_dhan: Callable[[Request], bool] | None):
        self.service = service
        self.can_use_dhan = can_use_dhan

    def _allowed(self, payload, request: Request):
        if self.can_use_dhan is None or self.can_use_dhan(request):
            return payload
        if payload.use_dhan is True:
            raise HTTPException(status_code=403, detail="Your role may not use Dhan market data")
        return payload.model_copy(update={"use_dhan": False})

    def _service(self) -> TradingAgentsService:
        if self.service is None:
            self.service = TradingAgentsService()
        return self.service

    def analyze(self, request: AnalysisRequest, http_request: Request):
        return self._service().analyze(self._allowed(request, http_request))

    def analyze_batch(self, request: BatchAnalysisRequest, http_request: Request):
        return self._service().analyze_many(self._allowed(request, http_request))

    def get_result(self, analysis_id: str):
        result = self._service().get_result(analysis_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Analysis not found")
        return result

    def profiles(self):
        return [{"name": p.name, "analysts": list(p.analysts), "debate_rounds": p.debate_rounds,
                 "risk_rounds": p.risk_rounds, "max_tool_rounds": p.max_tool_rounds,
                 "description": p.description} for p in PROFILES.values()]


from schemas.m2_analysis_schema import ManualAnalysis
from modules.M2_tradingagents.analysis.assessment import analyze_manual


def manual_analysis(request: Request, body: ManualAnalysis):
    if request.headers.get("x-tradex")!="local":
        raise HTTPException(403,"Use the local dashboard")
    desk = request.state.desk
    try:
        return analyze_manual(desk.scanner.store,desk.market,body)
    except ValueError:
        raise HTTPException(422,"Unable to complete research") from None
