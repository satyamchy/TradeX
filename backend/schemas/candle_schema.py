from datetime import datetime
from decimal import Decimal
from schemas.common_schema import Contract


class Candle(Contract):
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int


class CandleSeries(Contract):
    symbol: str
    observed_at: datetime
    candles: list[Candle]
