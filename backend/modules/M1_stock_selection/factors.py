"""Read the desk's completed studies, never future bars in replay."""

from datetime import timedelta
from schemas.market_schema import Query
from modules.M1_stock_selection.scanner.indicators import describe
from utils.nse_session import ist
from utils.nse_session import now_ist


class CandleFailure(ValueError):
    """Safe diagnostic for the scheduled watchlist, never a raw upstream message."""

    def __init__(self, symbol, reason):
        self.symbol = symbol
        super().__init__(reason)


def load(desk, cfg, *, strict=False, provider="DHAN"):
    if provider != "DHAN" and (provider != "YAHOO_FINANCE" or not strict or cfg.get("mode") != "PAPER"):
        raise ValueError("Fallback requires scheduled paper mode")
    end = now_ist().date()
    if cfg["watchlist"] == ["DEMO"]:
        from datetime import date

        end = date.fromisoformat(cfg["replayEnd"]) if "replayEnd" in cfg else end - timedelta(days=1)
    result = {}
    for symbol in cfg["watchlist"]:
        try:
            data = desk.market.load(Query(symbol=symbol, source=provider, refresh=True, end=end, start=end - timedelta(days=10)))
        except Exception as exc:
            if not strict:
                raise
            reason = "Candle request failed"
            if provider == "YAHOO_FINANCE":
                reason = "Yahoo history unavailable"
            elif isinstance(exc, PermissionError) and str(exc) == "Authentication failed":
                reason = "Dhan authentication failed"
            elif isinstance(exc, PermissionError):
                reason = "Access denied. Check Dhan Data API subscription and token"
            elif isinstance(exc, BlockingIOError):
                reason = "Dhan rate limit reached"
            elif isinstance(exc, ValueError):
                reason = "Check NSE symbol, history coverage and candle format"
            raise CandleFailure(symbol, reason) from None
        matches = (data.get("source") == "Dhan" if provider == "DHAN" else
                   data.get("provider") == "YAHOO_FINANCE" and data.get("source", "").startswith("Yahoo Finance"))
        if strict and (not matches or data.get("symbol") != symbol):
            raise CandleFailure(symbol, "Unexpected provider or symbol")
        if strict and not data.get("bars"):
            raise CandleFailure(symbol, "No completed candles")
        result[symbol] = data["bars"]
    return result


def snapshot(symbol, bars):
    bar = bars[-1]
    end = ist(bar["time"] + 300)
    row, _ = describe(bars[-6 * 75 :], 5, end, studied=True)
    return dict(
        row,
        symbol=symbol,
        minutes=5,
        horizon="INTRADAY",
        freshness="Completed candle",
        sectorChange=None,
        nifty=None,
    )


def breadth(universe):
    return sum(bars[-1]["close"] > bars[-1]["previousClose"] for bars in universe.values()) / len(universe)
