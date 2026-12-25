"""Turn Module 1's (symbol, exchange) into the Yahoo-style ticker TradingAgents needs."""

from __future__ import annotations

import re

EXCHANGE_SUFFIX = {"NSE": ".NS", "BSE": ".BO"}
INDIAN_SUFFIXES = (".NS", ".BO")

# Letters, digits and the few characters real tickers use (M&M, BAJAJ-AUTO, ^NSEI, RELIANCE.NS).
_TICKER_RE = re.compile(r"^[A-Z0-9&_\-^]+(\.[A-Z]{1,4})?$")


def to_yahoo_ticker(symbol: str, exchange: str = "NSE") -> str:
    """``RELIANCE`` + ``NSE`` -> ``RELIANCE.NS``. An already suffixed symbol is kept as is."""
    cleaned = (symbol or "").strip().upper()
    if not cleaned or len(cleaned) > 32 or not _TICKER_RE.match(cleaned):
        raise ValueError(f"Invalid stock symbol: {symbol!r}")
    if "." in cleaned:  # e.g. RELIANCE.NS, TCS.BO, AZN.L - caller already chose the market
        return cleaned
    suffix = EXCHANGE_SUFFIX.get((exchange or "").strip().upper())
    if suffix is None:
        raise ValueError(
            f"Unsupported exchange {exchange!r}; use one of {sorted(EXCHANGE_SUFFIX)} "
            "or pass a symbol that already has a market suffix"
        )
    return cleaned + suffix


def base_symbol(ticker: str) -> str:
    """``RELIANCE.NS`` -> ``RELIANCE``."""
    return ticker.rsplit(".", 1)[0] if "." in ticker else ticker


def exchange_of(ticker: str, fallback: str = "NSE") -> str:
    upper = ticker.upper()
    if upper.endswith(".NS"):
        return "NSE"
    if upper.endswith(".BO"):
        return "BSE"
    return fallback


def is_indian(ticker: str) -> bool:
    return ticker.upper().endswith(INDIAN_SUFFIXES)
