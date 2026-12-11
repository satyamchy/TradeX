"""Read the current confirmed position for one owner from the configured gateway."""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Protocol

from modules.M5_position_monitoring.schemas import ConfirmedOpenPosition


class PositionGateway(Protocol):
    async def get_open_positions(self) -> list[dict]: ...


class TradingGatewayConfirmedPositionProvider:
    """Expose only open positions returned by the configured paper gateway."""

    def __init__(self, gateway: PositionGateway, *, owner_id: int, clock=None):
        self._gateway = gateway
        self._owner_id = owner_id
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    async def get_open_position(
        self, *, owner_id: int, symbol: str, security_id: str, product_type: str
    ) -> ConfirmedOpenPosition | None:
        if owner_id != self._owner_id:
            return None
        for raw in await self._gateway.get_open_positions():
            quantity = int(raw.get("quantity") or 0)
            if (
                str(raw.get("symbol") or "").upper() == symbol.upper()
                and str(raw.get("security_id") or "") == security_id
                and str(raw.get("product_type") or "INTRADAY").upper() == product_type.upper()
                and quantity > 0
            ):
                average = Decimal(str(raw.get("average_price") or 0))
                if average <= 0:
                    return None
                return ConfirmedOpenPosition(
                    quantity=quantity,
                    average_price=average,
                    opened_at=self._clock().astimezone(timezone.utc),
                )
        return None
