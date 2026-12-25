"""One registry, read transport and account-wide budgets. Never retry writes."""
import json
from config.settings import process_credentials
import re
from collections import OrderedDict, defaultdict, deque
from concurrent.futures import Future
from copy import deepcopy
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import quote

import httpx
from utils.nse_session import now_ist

operations = json.loads(Path(__file__).with_name("operations.json").read_text(encoding="utf8"))


def search(term=""):
    terms = term.casefold().split()
    return {k: deepcopy(v) for k, v in operations.items()
            if all(t in f"{k} {v['group']} {v['method']} {v['url']}".casefold() for t in terms)}


class Denied(PermissionError):
    """Only raised for an upstream authentication or data entitlement denial."""


CANDLE_DENIED = "Dhan candle read denied. Check the token and market data subscription."


def check(payload, status=200):
    info = payload if isinstance(payload, dict) else {}
    failed = str(info.get("status", "")).lower() in {"failure", "failed", "error"}
    if (200 <= status < 300 and not failed and not info.get("errorCode")
            and not info.get("errorType") and info.get("status") != "error"):
        return
    details = str(info).lower()
    if status == 429 or re.search(r"dh-904|rl001|rate.limit|\b(429|805)\b", details):
        raise BlockingIOError("Dhan rate limit reached")
    if status in (401, 403) or re.search(
        r"dh-90[12]|\b(401|403|80[6-9]|810)\b|forbidden|permission|entitlement|"
        r"not subscribed|subscription|authentication|unauthori[sz]ed|invalid token|token expired|access.token", details
    ):
        raise Denied("Dhan access denied")
    raise ConnectionError("Dhan request failed")


class SingleFlight:
    """Per-user bounded cache. Concurrent readers join even a forced refresh."""
    def __init__(self, capacity=64):
        self.capacity = capacity
        self.lock = Lock()
        self.saved = OrderedDict()
        self.running = {}

    def read(self, key, load, *, refresh=False, cache=True):
        with self.lock:
            task = self.running.get(key)
            owner = task is None
            if owner:
                if cache and not refresh and key in self.saved:
                    self.saved.move_to_end(key)
                    return deepcopy(self.saved[key])
                task = self.running[key] = Future()
        if owner:
            try:
                value = load()
                if cache:
                    with self.lock:
                        self.saved[key] = value
                        if len(self.saved) > self.capacity:
                            self.saved.popitem(last=False)
                task.set_result(value)
            except BaseException as error:
                task.set_exception(error)
            finally:
                with self.lock:
                    del self.running[key]
        return deepcopy(task.result())


class Budget:
    def __init__(self):
        self.lock = Lock()
        self.windows = defaultdict(deque)
        self.daily = defaultdict(int)
        self.day = None
        self.chains = {}

    def reserve(self, name, body=None):
        group = operations[name]["group"]
        kind = {"Market Quote": "quotes", "Option Chain": "chain", "Orders": "orders",
                "Super Order": "orders", "Conditional and Multi Order": "orders",
                "Market Analytics": "data", "Historical Data": "data",
                "Expired Options Data": "data"}.get(group, "other")
        with self.lock:
            today = now_ist().date()
            if today != self.day:
                self.day = today
                self.daily.clear()
            now = monotonic()
            if kind == "chain":
                self.chains = {k: v for k, v in self.chains.items() if now-v < 8}
                key = (str(body["UnderlyingScrip"]), body.get("Expiry"))
                active = {k[0] for k in self.chains}
                if now-self.chains.get(key, -10) < 3 or (key[0] not in active and len(active) >= 10):
                    raise BlockingIOError("Option chain limit reached")
                self.chains[key] = now
                return
            recent = self.windows[kind]
            while recent and now-recent[0] >= 1:
                recent.popleft()
            limit = {"quotes": 1, "orders": 10, "data": 5, "other": 20}[kind]
            daily = {"orders": 7000, "data": 100000}.get(kind)
            if len(recent) >= limit or (daily and self.daily[kind] >= daily):
                raise BlockingIOError("Dhan rate limit reached")
            recent.append(now)
            self.daily[kind] += 1


_budgets = defaultdict(Budget)


def budget(client):
    return _budgets[client]


# Explicit allowlist. GET can also change account state (T-PIN, renewal).
READS = frozenset("""
getIP getOrders getOrderById getOrderByCorrelationId getTrades getTradesByOrderId
getSuperOrders getHoldings getPositions getFundLimits calculateMargin getLTP getOHLC
getQuote getDailyHistorical getIntradayHistorical getOptionChain getExpiryList
fetchTechnicalData fetchFundamentalData fetchMarketMovers fetchNewsHeadline
getAllConditionalTriggers getConditionalTriggerById edisInquiry getKillSwitchStatus
getPnlExit getLedgerReport getTradeHistory getExpiredOptionsData getGlobalStockOrders
getGlobalStockOrderById globalStockTransEstimate globalStockMarginCalculator
getGlobalStockTrades getGlobalStockTradesByScrip getGlobalStockMarketStatus
getGlobalStockHoldings getGlobalStockFundLimit
""".split())


class DhanAPI:
    """Bind to one account. credentials() resolves the current pair on every read."""
    def __init__(self, credentials, send=httpx.request):
        self.credentials = credentials
        self.send = send
        self.cache = SingleFlight()

    def read(self, name, *, path=None, query=None, body=None, refresh=False):
        if name not in READS:
            raise PermissionError("Operation requires a dedicated authorized workflow")
        op = operations[name]
        path, query = path or {}, query or {}
        if set(path) != set(re.findall(r"{([^}]+)}", op["url"])) or set(query) != set(op["query"]):
            raise ValueError("Invalid path or query parameters")
        if op["body"] != (body is not None) or any(k not in (body or {}) for k in op["required"]):
            raise ValueError("Check required Dhan body fields")
        if op["group"] == "Market Quote" and not 1 <= sum(map(len, body.values())) <= 1000:
            raise ValueError("Quote requests require 1 to 1000 IDs")
        if any(str(value) in {"", ".", ".."} for value in path.values()):
            raise ValueError("Invalid path value")
        url = op["url"].format_map({k: quote(str(v), safe="") for k,v in path.items()})
        key = (name, url, json.dumps([query, body], sort_keys=True, allow_nan=False))

        def load():
            client, token = self.credentials()
            if not client or not token:
                raise Denied("Connect Dhan")
            if body and str(body.get("dhanClientId", client)) != client:
                raise ValueError("Wrong account")
            budget(client).reserve(name, body)
            headers = {"access-token": token, "Accept": "application/json"}
            if "client-id" in op["headers"]:
                headers["client-id"] = client
            try:
                r = self.send(op["method"], url, params=query, json=body, headers=headers,
                              timeout=15, follow_redirects=False)
                try:
                    result = r.json()
                except ValueError:
                    check({}, r.status_code)
                    raise ConnectionError("Invalid Dhan response") from None
            except httpx.HTTPError:
                raise ConnectionError("Dhan transport unavailable") from None
            check(result, r.status_code)
            return result

        return self.cache.read(key, load, refresh=refresh)


_SESSION = None


def _http_session():
    global _SESSION
    if _SESSION is None:
        import requests

        _SESSION = requests.Session()
    return _SESSION


def daily_candles(session, plan, from_date, to_exclusive):
    client_id, token = process_credentials()
    from .dhan_auth import current_pair
    try:
        _, token = current_pair(client_id, token)
    except PermissionError:
        raise PermissionError("Dhan authentication unavailable") from None
    if not token:
        raise PermissionError("DHAN_ACCESS_TOKEN is not set")
    headers = {"access-token": token, "Content-Type": "application/json", "Accept": "application/json"}
    if client_id:
        headers["client-id"] = client_id
    body = {
        "securityId": str(plan.security_id), "exchangeSegment": plan.exchange_segment,
        "instrument": "EQUITY", "expiryCode": 0, "oi": False,
        "fromDate": from_date.isoformat(), "toDate": to_exclusive.isoformat(),
    }
    url = f"{plan.base_url.rstrip('/')}/charts/historical"
    session = session or _http_session()
    return session.post(url, json=body, headers=headers, timeout=plan.timeout)
