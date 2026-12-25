"""Synthetic and confirmed-position monitoring input contracts."""

from decimal import Decimal
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from schemas.common_schema import Contract, DecisionResult, ExecutionResult, PositionEvaluation, PositionSnapshot, PositionStatus


class MarketObservation(Contract):
    price: Decimal | None = Field(default=None, gt=0)
    captured_at: AwareDatetime | None = None
    market_open: bool = False


class MonitorRules(Contract):
    version: str = Field(min_length=1, max_length=32)
    stop_loss_price: Decimal | None = Field(default=None, gt=0)
    target_price: Decimal | None = Field(default=None, gt=0)
    square_off_at: AwareDatetime | None = None
    max_market_age_seconds: int = Field(default=30, gt=0)

    @model_validator(mode="after")
    def validate_price_rules(self) -> "MonitorRules":
        if self.stop_loss_price is not None and self.target_price is not None:
            if self.stop_loss_price >= self.target_price:
                raise ValueError("stop loss must be below the target for long positions")
        return self


class PositionMonitorInput(Contract):
    position_id: UUID
    symbol: str = Field(min_length=1, max_length=32)
    confirmed_open_quantity: int = Field(gt=0)
    average_price: Decimal = Field(gt=0)
    opened_at: AwareDatetime
    status: PositionStatus = PositionStatus.OPEN
    market: MarketObservation
    rules: MonitorRules


class ConfirmedOpenPosition(Contract):
    """Broker- or paper-ledger-confirmed open position snapshot."""

    quantity: int = Field(gt=0)
    average_price: Decimal = Field(gt=0)
    opened_at: AwareDatetime
    status: PositionStatus = PositionStatus.OPEN


class PositionExitOutcome(Contract):
    trigger_id: UUID
    deduplicated: bool = False
    decision: DecisionResult | None = None
    execution: ExecutionResult | None = None


__all__ = [
    "ConfirmedOpenPosition",
    "PositionExitOutcome",
    "MarketObservation",
    "MonitorRules",
    "PositionEvaluation",
    "PositionMonitorInput",
    "PositionSnapshot",
    "PositionStatus",
]
