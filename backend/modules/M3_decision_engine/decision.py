"""Cross-module orchestration from normalized analysis to a decision."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from config.logger import bind_log_context, reset_log_context
from schemas.common_schema import AnalysisResult, AnalysisStatus, EvaluateTradeRequest
from schemas.m3_decision_schema import DecisionResult


class AnalysisResultService(Protocol):
    async def get_analysis(self, analysis_id: UUID, *, owner_id: int) -> AnalysisResult | None: ...


class EntryDecisionService(Protocol):
    async def evaluate_entry(self, request: EvaluateTradeRequest, *, owner_id: int) -> DecisionResult: ...
    async def get_decision_for_analysis(
        self, analysis_id: UUID, *, owner_id: int
    ) -> DecisionResult | None: ...


class AnalysisUnavailable(ValueError):
    """The requested owner-scoped analysis result is not available."""


async def evaluate_trade(
    analyses: AnalysisResultService,
    decisions: EntryDecisionService,
    analysis_id: UUID,
    *,
    owner_id: int,
    strategy_key: str,
) -> DecisionResult:
    analysis = await analyses.get_analysis(analysis_id, owner_id=owner_id)
    if analysis is None or analysis.status is not AnalysisStatus.COMPLETED:
        raise AnalysisUnavailable("completed analysis was not found")
    existing = await decisions.get_decision_for_analysis(analysis_id, owner_id=owner_id)
    if existing is not None and existing.strategy_key == strategy_key:
        return existing
    tokens = bind_log_context(
        module="workflows",
        analysis_id=str(analysis_id),
        decision_strategy=strategy_key,
    )
    try:
        return await decisions.evaluate_entry(
            EvaluateTradeRequest(analysis_id=analysis_id, strategy_key=strategy_key),
            owner_id=owner_id,
        )
    finally:
        reset_log_context(tokens)



def load_assessment(paper, analysis_id: UUID):
    """Read the authenticated desk's advisory research without creating an intent."""
    from models.scan import completed_assessment
    from schemas.m2_analysis_schema import StockAnalysisResult
    with paper.transaction() as db:
        data = completed_assessment(db,analysis_id)
    if not data:
        raise AnalysisUnavailable("completed desk assessment was not found")
    return StockAnalysisResult.model_validate(data)



def paper_research(db, state, symbol, now):
    """An existing paper session keeps its strategy, sizing and approval gates."""
    if state["demo"] or state["config"]["mode"]!="PAPER":
        return None, None
    from models.scan import latest_intraday_assessment
    from schemas.m2_analysis_schema import StockAnalysisResult
    data = latest_intraday_assessment(db,symbol,now.replace(hour=0,minute=0,second=0,microsecond=0))
    if not data:
        return None, None
    result = StockAnalysisResult.model_validate(data)
    link = dict(analysis_id=str(result.analysis_id),correlation_id=result.correlation_id,
                recommendation=result.recommendation,reasoning=result.reasoning,
                invalidation_conditions=result.invalidation_conditions,expiry=result.expiry.isoformat())
    if result.recommendation!="CONSIDER_LONG":
        return link, "M2 " + result.recommendation
    if (result.data_freshness!="CURRENT" or not result.data_timestamp<=now<result.expiry
            or result.data_timestamp.timestamp()>state["bar"]+300
            or result.evidence.symbol!=symbol or result.exchange!="NSE"):
        return link, "M2 evidence expired or incompatible"
    return link, None
