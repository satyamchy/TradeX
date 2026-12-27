from datetime import datetime
from decimal import Decimal
from uuid import UUID
from pydantic import Field
from schemas.common_schema import Contract, AnalysisResult, DecisionResult, ExecutionResult, PositionEvaluation
from schemas.m2_job_schema import AnalysisJobView
from schemas.portfolio_schema import PositionExitOutcome


class PaperPositionView(Contract):
    symbol: str
    security_id: str
    product_type: str
    quantity: int
    average_price: Decimal
    current_price: Decimal | None = None
    unrealized_pnl: Decimal | None = None
    market_data_at: datetime | None = None


class PaperWorkflowView(Contract):
    analysis_id: UUID
    candidate_id: UUID
    symbol: str
    stage: str
    analysis_job: AnalysisJobView
    analysis: AnalysisResult | None = None
    decision: DecisionResult | None = None
    entry_order: ExecutionResult | None = None
    exit_orders: list[ExecutionResult] = Field(default_factory=list)
    position: PaperPositionView | None = None
    realized_pnl: Decimal = Decimal("0")
    final_pnl: Decimal | None = None


class PaperReassessmentView(Contract):
    symbol: str
    position_id: UUID
    evaluation: PositionEvaluation
    exit_outcome: PositionExitOutcome | None = None
    realized_pnl: Decimal = Decimal("0")
    final_pnl: Decimal | None = None
