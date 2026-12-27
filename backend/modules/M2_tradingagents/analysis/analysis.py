"""Single and batch TradingAgents entry points. Build the service on first use."""

from __future__ import annotations

from typing import TYPE_CHECKING

from schemas.m2_analysis_schema import (
    AnalysisRequest,
    AnalysisResponse,
    BatchAnalysisRequest,
    BatchAnalysisResponse,
)

if TYPE_CHECKING:
    from ..service import TradingAgentsService

_default_service: TradingAgentsService | None = None


def get_service() -> TradingAgentsService:
    """Shared service built from environment settings (created on first use)."""
    global _default_service
    if _default_service is None:
        from ..service import TradingAgentsService

        _default_service = TradingAgentsService()
    return _default_service


def analyze_stock(
    symbol: str,
    *,
    exchange: str = "NSE",
    analysis_profile: str = "INTRADAY",
    analysis_date=None,
    security_id: str | None = None,
    analysts: list[str] | None = None,
    use_dhan: bool | None = None,
) -> AnalysisResponse:
    """Analyse one stock and return the JSON-ready result for Module 3."""
    request = AnalysisRequest(
        symbol=symbol,
        exchange=exchange,
        security_id=security_id,
        analysis_profile=analysis_profile,
        analysis_date=analysis_date,
        analysts=analysts,
        use_dhan=use_dhan,
    )
    return get_service().analyze(request)


def analyze_stocks(
    stocks,
    *,
    exchange: str = "NSE",
    analysis_profile: str = "INTRADAY",
    analysis_date=None,
    analysts: list[str] | None = None,
    use_dhan: bool | None = None,
) -> BatchAnalysisResponse:
    """Analyse many stocks: names, or Module 1 ``candidates`` dicts."""
    batch = BatchAnalysisRequest(
        stocks=list(stocks),
        exchange=exchange,
        analysis_profile=analysis_profile,
        analysis_date=analysis_date,
        analysts=analysts,
        use_dhan=use_dhan,
    )
    return get_service().analyze_many(batch)
