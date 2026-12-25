from pydantic import BaseModel, Field


class EnableAutomationRequest(BaseModel):
    """Methods this trader may open. Existing positions are still managed either way."""

    methods: list[str] = Field(min_length=1)
    trading_index: str | None = None


class AutomationSettingsPatch(BaseModel):
    """Shared limits. Omitted fields stay as they are. Admin only."""

    max_positions: int | None = Field(default=None, ge=1)
    capital_per_trade_pct: float | None = None
    cash_reserve_pct: float | None = None
    take_profit_pct: float | None = None
    stop_loss_pct: float | None = None
    max_daily_loss_inr: float | None = None
    screener_limit: int | None = Field(default=None, ge=1)
    cycle_interval_seconds: int | None = Field(default=None, ge=30)
