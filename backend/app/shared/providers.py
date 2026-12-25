"""Compatibility exports for the module-owned market, risk, and position providers."""

from modules.M3_decision_engine.providers import (
    ApprovedIntentReader, Candle, CandleSeries, CurrentMarketReader, GatewayProvider, PendingExecutionReader, GatewayAccountRiskProvider as TradingGatewayAccountRiskProvider,
    GatewayMarketDataProvider as TradingGatewayMarketDataProvider, build_strategy_policy, risk_configuration,
)
from modules.M5_position_monitoring.provider import TradingGatewayConfirmedPositionProvider

__all__ = [
    "ApprovedIntentReader",
    "Candle",
    "CandleSeries",
    "CurrentMarketReader",
    "GatewayProvider",
    "PendingExecutionReader",
    "TradingGatewayAccountRiskProvider",
    "TradingGatewayMarketDataProvider",
    "build_strategy_policy",
    "risk_configuration",
    "TradingGatewayConfirmedPositionProvider",
]
