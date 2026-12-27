"""Cross-module orchestration from approved decisions to broker execution."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from config.logger import bind_log_context, reset_log_context
from modules.M4_execution.service import ExecutionServiceProtocol
from schemas.common_schema import DecisionStatus, ExecutionMode, ExecutionRequest
from schemas.m3_decision_schema import DecisionResult
from schemas.execution_schema import ExecutionResult


class DecisionNotExecutable(ValueError):
    """Decision is missing, rejected, or has no Module 3 approved intent."""


class ApprovedDecisionLookup(Protocol):
    async def get_decision(self, decision_id: UUID, *, owner_id: int) -> DecisionResult | None: ...


async def execute_order(
    decisions: ApprovedDecisionLookup,
    executions: ExecutionServiceProtocol,
    decision_id: UUID,
    *,
    owner_id: int,
    mode: ExecutionMode,
) -> ExecutionResult:
    decision = await decisions.get_decision(decision_id, owner_id=owner_id)
    if decision is None:
        raise DecisionNotExecutable("persisted decision was not found")
    if decision.status not in {DecisionStatus.BUY_APPROVED, DecisionStatus.SELL_APPROVED}:
        raise DecisionNotExecutable("decision is not approved for execution")
    intent = decision.order_intent
    if intent is None or intent.decision_id != decision.decision_id:
        raise DecisionNotExecutable("approved decision has no matching persisted order intent")

    tokens = bind_log_context(
        module="workflows",
        decision_id=str(decision_id),
    )
    try:
        return await executions.execute_order(
            ExecutionRequest(order_intent_id=intent.order_intent_id, execution_mode=mode),
            owner_id=owner_id,
        )
    finally:
        reset_log_context(tokens)
