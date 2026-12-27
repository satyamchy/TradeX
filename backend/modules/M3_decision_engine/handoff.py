"""Cross-module orchestration from normalized analysis to a decision."""

from __future__ import annotations

from uuid import UUID

from schemas.m3_decision_schema import DecisionResult

from .decision import (
    AnalysisResultService,
    AnalysisUnavailable,
    EntryDecisionService,
    evaluate_trade,
)


class AnalysisDecisionWorkflow:
    """Load a completed result and delegate all signal/risk rules to Module 3."""

    def __init__(self, analyses: AnalysisResultService, decisions: EntryDecisionService):
        self._analyses = analyses
        self._decisions = decisions

    async def evaluate_entry(
        self,
        analysis_id: UUID,
        *,
        owner_id: int,
        strategy_key: str,
    ) -> DecisionResult:
        return await evaluate_trade(
            self._analyses, self._decisions, analysis_id, owner_id=owner_id, strategy_key=strategy_key
        )


__all__ = ["AnalysisDecisionWorkflow", "AnalysisUnavailable"]
