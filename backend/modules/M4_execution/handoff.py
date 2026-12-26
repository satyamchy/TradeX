"""Cross-module orchestration from approved decisions to broker execution."""

from __future__ import annotations

from uuid import UUID

from config.logger import bind_log_context, reset_log_context
from schemas.common_schema import ExecutionMode
from schemas.execution_schema import ExecutionResult

from .orders import ApprovedDecisionLookup, DecisionNotExecutable, execute_order
from .service import ExecutionServiceProtocol


class DecisionExecutionWorkflow:
    """Only pass persisted Module 3 approval to Module 4 for revalidation."""

    def __init__(self, decisions: ApprovedDecisionLookup, executions: ExecutionServiceProtocol):
        self._decisions = decisions
        self._executions = executions

    async def execute_decision(
        self,
        decision_id: UUID,
        *,
        owner_id: int,
        mode: ExecutionMode,
    ) -> ExecutionResult:
        return await execute_order(
            self._decisions, self._executions, decision_id, owner_id=owner_id, mode=mode
        )

    async def reconcile_order(self, order_id: UUID, *, owner_id: int) -> ExecutionResult:
        tokens = bind_log_context(module="workflows", order_id=str(order_id))
        try:
            return await self._executions.reconcile_order(order_id, owner_id=owner_id)
        finally:
            reset_log_context(tokens)


__all__ = ["DecisionExecutionWorkflow", "DecisionNotExecutable"]
