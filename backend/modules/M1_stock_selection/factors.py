"""Read the desk's completed studies, never future bars in replay."""

from datetime import timedelta
from schemas.market_schema import Query
from modules.M1_stock_selection.scanner.indicators import describe
from utils.nse_session import ist
from utils.nse_session import now_ist


def load(desk, cfg, *, strict=False):
    end = now_ist().date()
    if cfg["watchlist"] == ["DEMO"]:
        from datetime import date

        end = date.fromisoformat(cfg["replayEnd"]) if "replayEnd" in cfg else end - timedelta(days=1)
    result = {}
    for symbol in cfg["watchlist"]:
        data = desk.market.load(Query(symbol=symbol, source="DHAN", refresh=True, end=end, start=end - timedelta(days=10)))
        if strict and (data.get("source") != "Dhan" or data.get("symbol") != symbol):
            raise ValueError("Expected verified Dhan market data")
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
