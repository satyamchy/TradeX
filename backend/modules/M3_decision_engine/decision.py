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
