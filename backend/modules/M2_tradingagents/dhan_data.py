"""Optional Dhan historical prices for the TradingAgents analysts. OFF unless the operator allows it.

How it plugs in (nothing in ``vendor/`` is edited):
  * ``service.py`` decides per analysis whether Dhan is used and, if so, puts a ``DhanPlan``
    (ticker, Dhan security id, segment, fallback flag, run id: NO secrets) into the run's
    TradingAgents config under ``m2_dhan``. TradingAgents hands that config to every tool call
    of the run, in every thread, so parallel analyses never see each other's plan.
  * ``install()`` wraps upstream's ``load_ohlcv`` (used by the indicators and the price
    snapshot) and registers a ``dhan`` vendor for the ``get_stock_data`` tool. Both act ONLY
    when the run's plan names the very symbol being asked for; everything else goes to Yahoo.
  * If Dhan fails: with fallback the call is answered by Yahoo (and counted, so the result says
    so); without fallback a typed vendor error is raised and the service fails closed (REVIEW).

Dhan API: ``POST {base}/charts/historical`` (daily candles), header ``access-token``.
Needs a Dhan *Data API* subscription. Written from Dhan's public docs and tested with a fake
HTTP layer, NOT against a live account: run one stock and read ``data_source`` in the result.
The token (``DHAN_ACCESS_TOKEN``) and ``DHAN_CLIENT_ID`` are read from the environment per call.
"""

from __future__ import annotations

from modules.M6_activity.events import operation

import functools
import importlib
import logging
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import date

import pandas as pd

from .errors import redact
from .settings import DEFAULT_DHAN_BASE_URL

logger = logging.getLogger("m2_tradingagents")

SEGMENTS = {"NSE": "NSE_EQ", "BSE": "BSE_EQ"}
COLUMNS = ["Date", "Open", "High", "Low", "Close", "Volume"]
_IST_SHIFT = pd.Timedelta(hours=5, minutes=30)        # India has no DST: a fixed shift is exact
_ATTEMPTS = 3                                         # 1 try + 2 retries for 429 / 5xx / network errors
_CACHE_SECONDS = 900                                  # same lifetime upstream gives its own same-day price cache
_CACHE_MAX_ENTRIES = 64
_ROUTED_MODULES = (                                   # every place upstream binds ``load_ohlcv`` by name
    "tradingagents.dataflows.vendors.yahoo.market",
    "tradingagents.dataflows.vendors.yahoo.snapshot",
)

# Replaced in tests; created lazily so importing this module needs no network library.
_SESSION = None


# ----------------------------------------------------------------------- errors


class DhanError(Exception):
    """Base for every Dhan problem. The messages are safe to log: secrets are removed."""


class DhanNotConfigured(DhanError):
    """No token, or Dhan rejected it (expired / invalid / no Data API access)."""


class DhanUnavailable(DhanError):
    """Throttled, server error or network failure. A retry later may work."""


class DhanNoData(DhanError):
    """Dhan answered but returned nothing usable for this request."""


# ----------------------------------------------------------------------- plan


@dataclass(frozen=True)
class DhanPlan:
    """Everything a tool call needs to read ONE stock from Dhan. Contains no secrets."""

    ticker: str            # Yahoo-style ticker the agents use, e.g. RELIANCE.NS
    security_id: str       # Dhan's numeric id (from Module 1)
    exchange_segment: str  # NSE_EQ | BSE_EQ
    fallback: bool = True  # on a Dhan failure let Yahoo answer
    run_id: str = ""       # the analysis id, used to count failures for the result
    base_url: str = DEFAULT_DHAN_BASE_URL
    timeout: float = 15.0

    def to_config(self) -> dict:
        return asdict(self)

    @classmethod
    def from_config(cls, data: dict) -> "DhanPlan":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


def has_credentials() -> bool:
    return bool(os.getenv("DHAN_ACCESS_TOKEN"))


def _scrub(text: str) -> str:
    """Remove the token (and anything that looks like a secret) from text before it is shown."""
    token = os.getenv("DHAN_ACCESS_TOKEN")
    if token:
        text = text.replace(token, "[REDACTED]")
    return redact(text)


# ----------------------------------------------------------------------- HTTP client

_THROTTLE_LOCK = threading.Lock()
_LAST_CALL = [0.0]


def _http_session():
    global _SESSION
    if _SESSION is None:
        import requests

        _SESSION = requests.Session()
    return _SESSION


class DhanHistoricalClient:
    """Daily candles from ``/charts/historical``. ``session`` is injectable for tests."""

    min_interval = 0.25   # seconds between calls, process wide: stays under Dhan's data API rate limit

    def __init__(self, session=None):
        self._session = session

    def daily(self, plan: DhanPlan, from_date: date, to_exclusive: date) -> pd.DataFrame:
        """Daily OHLCV from ``from_date`` up to (NOT including) ``to_exclusive``."""
        token = os.getenv("DHAN_ACCESS_TOKEN")
        from app.dhan.auth import current_pair
        try:
            _, token = current_pair(os.getenv("DHAN_CLIENT_ID"), token)
        except PermissionError:
            raise DhanNotConfigured("Dhan authentication unavailable") from None
        if not token:
            raise DhanNotConfigured("DHAN_ACCESS_TOKEN is not set")
        headers = {"access-token": token, "Content-Type": "application/json", "Accept": "application/json"}
        client_id = os.getenv("DHAN_CLIENT_ID")
        if client_id:
            headers["client-id"] = client_id
        body = {
            "securityId": str(plan.security_id), "exchangeSegment": plan.exchange_segment,
            "instrument": "EQUITY", "expiryCode": 0, "oi": False,
            "fromDate": from_date.isoformat(), "toDate": to_exclusive.isoformat(),
        }
        url = f"{plan.base_url.rstrip('/')}/charts/historical"
        session = self._session or _http_session()

        last: DhanError | None = None
        for attempt in range(_ATTEMPTS):
            if attempt:
                time.sleep(0.5 * 2 ** (attempt - 1))          # 0.5 s, then 1 s
            self._throttle()
            try:
                with operation("M2", "api_call", provider="dhan", method="historical_candles", attempt=attempt + 1) as activity:
                    response = session.post(url, json=body, headers=headers, timeout=plan.timeout)
                    activity["http_status"] = response.status_code
                    if response.status_code != 200:
                        activity["error"] = "HTTP_FAILURE"
            except Exception as exc:  # noqa: BLE001 - requests raises many network error types
                last = DhanUnavailable(f"network error: {type(exc).__name__}")
                continue
            status = response.status_code
            if status == 200:
                return self._checked(self._parse(response), from_date, to_exclusive)
            if status in (401, 403):
                raise DhanNotConfigured(f"Dhan rejected the access token (HTTP {status}): it may be expired, "
                                        "invalid, or lack Data API access")
            if status == 429 or status >= 500:
                last = DhanUnavailable(f"HTTP {status}: {self._detail(response)}")
                continue
            raise DhanNoData(f"Dhan rejected the request (HTTP {status}): {self._detail(response)}")
        raise last or DhanUnavailable("Dhan did not answer")

    # ------------------------------------------------------------------ helpers

    def _throttle(self) -> None:
        interval = type(self).min_interval
        if interval <= 0:
            return
        with _THROTTLE_LOCK:
            wait = interval - (time.monotonic() - _LAST_CALL[0])
            if wait > 0:
                time.sleep(wait)
            _LAST_CALL[0] = time.monotonic()

    @staticmethod
    def _detail(response) -> str:
        try:
            data = response.json()
            if isinstance(data, dict) and (data.get("errorCode") or data.get("errorMessage")):
                return _scrub(f"{data.get('errorCode', '')} {data.get('errorMessage', '')}".strip())[:200]
        except Exception:  # noqa: BLE001
            pass
        return _scrub(str(getattr(response, "text", "") or "no details").strip())[:200]

    @staticmethod
    def _parse(response) -> pd.DataFrame:
        """Dhan's parallel arrays -> a DataFrame with Date, Open, High, Low, Close, Volume."""
        try:
            data = response.json()
        except Exception as exc:  # noqa: BLE001
            raise DhanNoData("Dhan reply was not JSON") from exc
        keys = ("open", "high", "low", "close", "volume", "timestamp")
        if not isinstance(data, dict) or any(not isinstance(data.get(k), list) for k in keys):
            raise DhanNoData("Dhan reply had an unexpected shape")
        count = len(data["timestamp"])
        if any(len(data[k]) != count for k in keys):
            raise DhanNoData("Dhan candle arrays have different lengths")
        if count == 0:
            return pd.DataFrame(columns=COLUMNS)
        frame = pd.DataFrame({
            # Unix epoch seconds -> the IST calendar date of the (IST-midnight) daily candle.
            "Date": (pd.to_datetime(pd.Series(data["timestamp"], dtype="float64"), unit="s") + _IST_SHIFT).dt.normalize(),
            "Open": data["open"], "High": data["high"], "Low": data["low"],
            "Close": data["close"], "Volume": data["volume"],
        })
        for column in COLUMNS[1:]:
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        frame = frame.dropna(subset=["Close"])
        frame = frame[(frame[["Open", "High", "Low", "Close"]] > 0).all(axis=1)]
        return frame.drop_duplicates("Date", keep="last").sort_values("Date").reset_index(drop=True)

    @staticmethod
    def _checked(frame: pd.DataFrame, from_date: date, to_exclusive: date) -> pd.DataFrame:
        """Refuse candles dated outside what we asked for (guards against an unknown timestamp
        format silently shifting every date): the caller then falls back instead of using them."""
        if frame.empty:
            return frame
        lo, hi = pd.Timestamp(from_date) - pd.Timedelta(days=1), pd.Timestamp(to_exclusive) + pd.Timedelta(days=1)
        inside = frame["Date"].between(lo, hi).mean()
        if inside < 0.9:
            raise DhanNoData("Dhan candle dates did not match the requested range")
        return frame


# ----------------------------------------------------------------------- download cache

_CACHE: dict[tuple, tuple[float, pd.DataFrame]] = {}
_CACHE_LOCK = threading.RLock()


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def get_daily_frame(plan: DhanPlan, as_of_date) -> pd.DataFrame:
    """About 5 years of daily candles ending on ``as_of_date``. One download per stock and
    date, reused by the stock-data tool, the indicators and the price snapshot."""
    as_of = pd.Timestamp(as_of_date).normalize()
    key = (plan.security_id, plan.exchange_segment, as_of.date())
    with _CACHE_LOCK:  # serialises downloads: parallel analysts must not fetch the same history twice
        hit = _CACHE.get(key)
        if hit is not None and time.monotonic() - hit[0] < _CACHE_SECONDS:
            return hit[1].copy()
        frame = DhanHistoricalClient().daily(
            plan, (as_of - pd.DateOffset(years=5)).date(), (as_of + pd.Timedelta(days=1)).date())
        if len(_CACHE) >= _CACHE_MAX_ENTRIES:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = (time.monotonic(), frame)
        return frame.copy()


# ----------------------------------------------------------------------- per-run failure counters


@dataclass
class DhanRunStats:
    ok: int = 0
    failures: list[str] = field(default_factory=list)


_RUNS: dict[str, DhanRunStats] = {}
_RUNS_LOCK = threading.Lock()


def begin_run(run_id: str) -> None:
    with _RUNS_LOCK:
        _RUNS[run_id] = DhanRunStats()


def end_run(run_id: str) -> DhanRunStats:
    with _RUNS_LOCK:
        return _RUNS.pop(run_id, DhanRunStats())


def _record(run_id: str, *, failure: str | None = None) -> None:
    with _RUNS_LOCK:
        stats = _RUNS.get(run_id)
        if stats is None:
            return
        if failure is None:
            stats.ok += 1
        elif failure not in stats.failures and len(stats.failures) < 20:
            stats.failures.append(failure[:300])


# ----------------------------------------------------------------------- routing into TradingAgents


def _plan_for(symbol) -> DhanPlan | None:
    """The run's plan, but only when the tool is being asked about the plan's own stock."""
    from tradingagents.dataflows.config import get_config

    data = get_config().get("m2_dhan")
    if not isinstance(data, dict) or str(symbol or "").strip().upper() != str(data.get("ticker", "")).upper():
        return None
    return DhanPlan.from_config(data)


def _vendor_error(symbol: str, exc: DhanError):
    """Dhan problem -> the typed error TradingAgents' router already knows how to handle."""
    from tradingagents.dataflows.errors import NoMarketDataError, VendorNotConfiguredError, VendorUnavailableError

    message = f"Dhan: {exc}"
    if isinstance(exc, DhanNotConfigured):
        return VendorNotConfiguredError(message)
    if isinstance(exc, DhanUnavailable):
        return VendorUnavailableError(message)
    return NoMarketDataError(symbol, None, message)


def _checked_frame(plan: DhanPlan, symbol: str, as_of_date, *, start=None) -> pd.DataFrame:
    """Dhan candles up to ``as_of_date`` (no look-ahead), validated like upstream's own loader."""
    from tradingagents.dataflows.errors import NoMarketDataError
    from tradingagents.dataflows.vendors.yahoo.ohlcv import _assert_ohlcv_not_stale, _clean_dataframe

    as_of = pd.Timestamp(as_of_date).normalize()
    frame = get_daily_frame(plan, as_of)
    if frame.empty:
        raise DhanNoData("Dhan returned no daily candles")
    data = _clean_dataframe(frame)
    data = data[data["Date"] <= as_of]
    if start is not None:
        data = data[data["Date"] >= pd.Timestamp(start)]
    if data.empty:
        raise DhanNoData("Dhan has no candles in the requested range")
    try:
        _assert_ohlcv_not_stale(data, str(as_of.date()), symbol)
    except NoMarketDataError as exc:
        raise DhanNoData(str(exc)) from exc
    return data


def _make_routed(original):
    @functools.wraps(original)
    def routed(symbol, as_of_date, fill_gaps=True):
        plan = _plan_for(symbol)
        if plan is None:
            return original(symbol, as_of_date, fill_gaps)

        try:
            data = _checked_frame(plan, symbol, as_of_date)
            data = data.dropna(subset=["Close"]).copy()
            _record(plan.run_id)
            return data
        except DhanError as exc:
            error = _vendor_error(symbol, exc)
            _record(plan.run_id, failure=f"{type(error).__name__}: {error}")
            if plan.fallback:
                logger.warning("Dhan prices unavailable for %s (%s); using Yahoo", symbol, type(exc).__name__)
                return original(symbol, as_of_date, False)
            raise error from exc

    routed._m2_routed = True
    return routed


def get_dhan_stock_data(symbol: str, start_date: str, end_date: str) -> str:
    """The ``dhan`` vendor for TradingAgents' ``get_stock_data`` tool (same CSV style as Yahoo's)."""
    from tradingagents.dataflows.errors import VendorNotConfiguredError

    plan = _plan_for(symbol)
    if plan is None:  # not this run's stock: the router moves on to the next vendor
        raise VendorNotConfiguredError("Dhan is not active for this symbol")
    try:
        data = _checked_frame(plan, symbol, end_date, start=start_date)
    except DhanError as exc:
        error = _vendor_error(symbol, exc)
        _record(plan.run_id, failure=f"{type(error).__name__}: {error}")
        raise error from exc
    _record(plan.run_id)
    table = data[COLUMNS].copy()
    table["Date"] = table["Date"].dt.strftime("%Y-%m-%d")
    table[["Open", "High", "Low", "Close"]] = table[["Open", "High", "Low", "Close"]].round(2)
    table["Volume"] = table["Volume"].round().astype("int64")
    return (f"# Stock data for {symbol.upper()} from {start_date} to {end_date}\n"
            f"# Source: Dhan historical data API (daily candles)\n"
            f"# Total records: {len(table)}\n\n" + table.to_csv(index=False))


_INSTALL_LOCK = threading.Lock()


def install() -> None:
    """Wrap upstream's price loader and register the ``dhan`` vendor. Safe to call many times."""
    from tradingagents.dataflows import router

    with _INSTALL_LOCK:
        for name in _ROUTED_MODULES:
            module = importlib.import_module(name)
            current = getattr(module, "load_ohlcv", None)
            if current is not None and not getattr(current, "_m2_routed", False):
                module.load_ohlcv = _make_routed(current)
        router.VENDOR_METHODS["get_stock_data"].setdefault("dhan", get_dhan_stock_data)


def uninstall() -> None:
    """Undo ``install`` (used by tests)."""
    from tradingagents.dataflows import router

    with _INSTALL_LOCK:
        for name in _ROUTED_MODULES:
            module = importlib.import_module(name)
            current = getattr(module, "load_ohlcv", None)
            if getattr(current, "_m2_routed", False):
                module.load_ohlcv = current.__wrapped__
        router.VENDOR_METHODS["get_stock_data"].pop("dhan", None)
