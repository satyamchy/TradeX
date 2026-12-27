"""Read-only Dhan adapter. Only allowlisted fields leave the server."""

from config.settings import live_ready
from threading import RLock
from modules.M6_activity.activity import operation
from .dhan_service import DhanAPI, Denied
from .dhan_service import budget, check

from dhanhq import dhanhq
from utils.nse_session import now_ist

BOOKS = {
    "Orders": ("get_order_list", "orderId tradingSymbol exchangeSegment securityId productType transactionType remainingQuantity quantity filledQty price averageTradedPrice orderStatus updateTime"),
    "Positions": ("get_positions", "tradingSymbol securityId exchangeSegment netQty costPrice buyAvg sellAvg realizedProfit unrealizedProfit productType"),
    "Holdings": ("get_holdings", "tradingSymbol securityId exchange totalQty availableQty avgCostPrice isin"),
    "Trades": ("get_trade_book", "orderId tradingSymbol exchangeSegment securityId productType transactionType tradedQuantity tradedPrice exchangeTime"),
}


class ReadDenied(Denied):
    """The provider explicitly denied this read."""


class DhanBroker:
    """One SDK session per account."""

    def __init__(self, client=None, token=None, *, session=None):
        self.session = session
        self.lock = RLock()
        self._pair = (client, token)
        self._sdk = None
        self.api = DhanAPI(self.credentials)
        if client and token:
            self._configure(client, token)

    def credentials(self, *, trading=False):
        return self.session.pair(trading=trading) if self.session else self._pair

    def _configure(self, client, token):
        self._pair = client, token
        self._sdk = dhanhq(client, token)
        self._sdk.timeout = 10

    @property
    def sdk(self):
        if self.session:
            with self.lock:
                pair = self.credentials()
                if self._pair != pair:
                    self._configure(*pair)
        return self._sdk

    @sdk.setter
    def sdk(self, sdk):
        self._sdk = sdk

    def read(self, method: str, *args):
        methods = {"get_order_list":"getOrders","get_positions":"getPositions",
                   "get_holdings":"getHoldings","get_trade_book":"getTrades",
                   "get_fund_limits":"getFundLimits","get_trade_history":"getTradeHistory",
                   "quote_data":"getQuote","intraday_minute_data":"getIntradayHistorical",
                   "get_order_by_correlationID":"getOrderByCorrelationId"}
        sdk = self.sdk
        if not sdk:
            raise Denied("Connect Dhan first")
        budget(self._pair[0]).reserve(methods[method])
        with operation("M4", "api_call", provider="dhan", method=method):
            return _read_sdk(sdk, method, args)

    def account(self) -> dict:
        """Validate credentials with funds and independently refresh each book."""
        if not self.session and not self.sdk:
            return {"status": "Offline · connect Dhan in Settings"}
        try:
            reading = "Funds"
            data = self.read("get_fund_limits")
            result = dict(status="Connected",
                          verified=bool(data.get("dhanClientId")) and str(data["dhanClientId"])==str(getattr(self.sdk,"client_id",None)),
                          synced=now_ist().isoformat(timespec="seconds"),
                          available=data.get("availabelBalance", data.get("availableBalance")),
                          used=data.get("utilizedAmount"))
            for name, (method, fields) in BOOKS.items():
                reading = name
                try:
                    result[name] = [{k: row.get(k) for k in fields.split()} for row in self.read(method)]
                except (PermissionError, BlockingIOError):
                    raise
                except Exception:
                    result[name] = None
            for enrich in (self.portfolio_quotes,self.purchase_history):
                try:
                    enrich(result)
                except Exception:
                    result[enrich.__name__+"Unavailable"] = True
            return result
        except ReadDenied:
            # Discard partial books so monitoring cannot use an incomplete sync.
            return {"status": f"Dhan read denied for {reading}. Check access in Settings."}
        except PermissionError:
            return {"status": "Authentication failed · replace the Dhan token in Settings"}
        except BlockingIOError:
            return {"status": "Dhan rate limited · refresh later"}
        except Exception:
            return {"status": "Dhan unavailable · check network and credentials"}

    def instruments(self, refresh=False):
        import csv
        import httpx
        from io import StringIO
        def load():
            response = httpx.get("https://images.dhan.co/api-data/api-scrip-master.csv",timeout=20)
            response.raise_for_status()
            master = {}
            for row in csv.DictReader(StringIO(response.content.decode("utf-8-sig"))):
                if row["SEM_SEGMENT"] == "E":
                    key = row["SEM_EXM_EXCH_ID"], row["SEM_TRADING_SYMBOL"].strip().upper()
                    master.setdefault(key, set()).add(row["SEM_SMST_SECURITY_ID"])
            if not master:
                raise ConnectionError("Instrument master unavailable")
            return master
        with self.lock:
            if refresh or not hasattr(self, "master"):
                self.master = load()
            return self.master

    def resolve(self, symbol, exchange="NSE"):
        if not self.sdk:
            raise Denied("Connect Dhan first")
        ids = self.instruments().get((exchange,symbol.upper()),set())
        if len(ids) != 1:
            raise ValueError("Unknown or ambiguous exchange symbol")
        return next(iter(ids))

    def history(self, symbol, start, end, minutes=1, exchange="NSE"):
        security = self.resolve(symbol) if exchange=="NSE" else self.resolve(symbol,exchange)
        if minutes == 1440:
            return self.api.read("getDailyHistorical", body=dict(securityId=security,
                exchangeSegment=exchange+"_EQ", instrument="EQUITY",
                fromDate=str(start), toDate=str(end)), refresh=True)
        return self.read("intraday_minute_data", security, exchange+"_EQ", "EQUITY",
                         str(start), str(end), minutes)

    def cash_spreads(self, ids):
        """One full quote batch. Missing or crossed depth remains unknown."""
        packets = self.api.read("getQuote",body={"NSE_EQ":list(map(int,ids))},refresh=True)["data"]["NSE_EQ"]
        spreads = {}
        for key in ids:
            try:
                depth = packets[str(key)]["depth"]
                bid, ask = (float(depth[side][0]["price"]) for side in ("buy","sell"))
                if 0 < bid <= ask < float("inf"):
                    spreads[str(key)] = 200*(ask-bid)/(ask+bid)
            except (KeyError,IndexError,TypeError,ValueError):
                continue
        return spreads

    def cash_company(self, security_id, refresh=False):
        packet = self.api.read("fetchFundamentalData", body=dict(securityId=str(security_id),
            exchangeSegment="NSE_EQ",instrument="EQUITY",metrics=["CO"]),refresh=refresh)
        if str(packet.get("securityId"))!=str(security_id):
            return None
        return packet["data"]["CO"]

    def cash_eps(self, security_id, refresh=False):
        from math import isfinite
        company = self.cash_company(security_id,refresh)
        if not company:
            return None
        value = float(company["EPS"])
        return value if isfinite(value) else None

    def quotes(self, symbols):
        """Batch read last trades. Never substitute a candle for an absent quote."""
        if not self.sdk:
            raise PermissionError("No token")
        mapping = {}
        for symbol in symbols:
            try:
                mapping[str(int(self.resolve(symbol)))] = symbol
            except ValueError:
                continue
        if not mapping:
            return []
        payload = self.read("quote_data", {"NSE_EQ":list(map(int,mapping))})
        packets = payload.get("data",payload).get("NSE_EQ",{})
        rows = []
        for key,symbol in mapping.items():
            packet = packets.get(key,{})
            levels = packet.get("ohlc") or {}
            rows.append(dict(symbol=symbol,ltp=packet.get("last_price"),change=packet.get("net_change"),
                             volume=packet.get("volume"),lastTrade=packet.get("last_trade_time"),
                             open=levels.get("open"),high=levels.get("high"),low=levels.get("low"),
                             priorClose=levels.get("close")))
        return rows


    def portfolio_quotes(self, account: dict) -> None:
        """One snapshot for equity exposures. ALL holdings need a verified NSE mapping."""
        securities = {}
        instruments = []
        for book in ("Positions","Holdings"):
            for item in account.get(book) or []:
                segment = item.get("exchangeSegment") or item.get("exchange")
                sid = str(item.get("securityId") or "")
                if not sid.isdigit():
                    continue
                if segment=="ALL":
                    try:
                        if str(self.resolve(item["tradingSymbol"])) != sid:
                            continue
                        segment = "NSE_EQ"
                    except Exception:
                        continue
                segment = {"NSE":"NSE_EQ","BSE":"BSE_EQ"}.get(segment,segment)
                if segment not in ("NSE_EQ","BSE_EQ"):
                    continue
                instruments.append((item,segment,sid))
                securities.setdefault(segment,set()).add(int(sid))
        if not securities:
            return
        payload = self.read("quote_data",{k:sorted(v) for k,v in securities.items()})
        packets = payload.get("data",payload)
        for item,segment,sid in instruments:
            packet = packets.get(segment,{}).get(sid,{})
            item.update(ltp=packet.get("last_price"),quoteSegment=segment,
                        lastTrade=packet.get("last_trade_time"),quotedAt=now_ist().isoformat())

    def purchase_history(self, account:dict) -> None:
        """Fetch a bounded recent fill history. Missing provenance stays unknown."""
        from datetime import timedelta
        if not account.get("Holdings"):
            return
        today = now_ist().date()
        fields = BOOKS["Trades"][1].split()
        rows = self.read("get_trade_history",str(today-timedelta(days=29)),str(today),0)
        account["RecentTrades"] = [{k:r.get(k) for k in fields} for r in rows if isinstance(r,dict)]


def _read_sdk(sdk, method, args):
    result = getattr(sdk, method)(*args)
    try:
        check(result)
        check(result.get('data'))
    except Denied:
        if "invalid token" in str(result).lower() or "dh-901" in str(result).lower():
            raise PermissionError("Authentication failed") from None
        raise ReadDenied("Dhan access denied") from None
    return result["data"]


def submit_ioc(broker, intent, *, authorized, live_enabled):
    """Submit once after the command service commits its authorized sent intent."""
    if not live_enabled or not live_ready() or authorized != str(now_ist().date()):
        raise PermissionError("Live order authorization unavailable")
    if not intent.get("sent"):
        raise ValueError("Committed order intent required")
    with operation("M4", "api_call", provider="dhan", method="place_order"):
        broker.sdk.place_order(
            security_id=intent["security_id"],
            exchange_segment="NSE_EQ",
            transaction_type=intent["side"],
            quantity=intent["quantity"],
            order_type="LIMIT",
            product_type="INTRADAY",
            price=float(intent["limit"]),
            validity="IOC",
            tag=intent["id"],
        )
