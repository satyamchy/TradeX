"""Read-only Dhan adapter. Only allowlisted fields leave the server."""

import re

from dhanhq import dhanhq
from app.trading.nse_session import now_ist

BOOKS = {
    "Orders": ("get_order_list", "orderId tradingSymbol exchangeSegment securityId productType transactionType remainingQuantity quantity filledQty price averageTradedPrice orderStatus updateTime"),
    "Positions": ("get_positions", "tradingSymbol securityId exchangeSegment netQty costPrice buyAvg sellAvg realizedProfit unrealizedProfit productType"),
    "Holdings": ("get_holdings", "tradingSymbol securityId exchange totalQty availableQty avgCostPrice isin"),
    "Trades": ("get_trade_book", "orderId tradingSymbol exchangeSegment securityId productType transactionType tradedQuantity tradedPrice exchangeTime"),
}


class ReadDenied(PermissionError):
    """The provider explicitly denied this read."""


class DhanBroker:
    """One SDK session per account."""

    def __init__(self, client=None, token=None):
        self.sdk = dhanhq(client, token) if client and token else None
        if self.sdk:
            self.sdk.timeout = 5

    def read(self, method: str, *args):
        result = getattr(self.sdk, method)(*args)
        if result.get("status") != "success":
            details = str(result.get("remarks")).lower()
            if re.search(r"\b403\b", details) or any(x in details for x in ("forbidden", "permission", "entitlement", "not subscribed")):
                raise ReadDenied
            if re.search(r"\b401\b", details) or any(x in details for x in ("token", "auth", "dh-901")):
                raise PermissionError
            if re.search(r"\b429\b", details) or "rate limit" in details:
                raise BlockingIOError
            raise ConnectionError
        return result["data"]

    def account(self) -> dict:
        """Validate credentials with funds and independently refresh each book."""
        if not self.sdk:
            return {"status": "Offline · connect Dhan in Settings"}
        try:
            reading = "Funds"
            data = self.read("get_fund_limits")
            result = dict(status="Connected", synced=now_ist().isoformat(timespec="seconds"),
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
            return {"status": "Dhan rate limited · retrying in 60 seconds"}
        except Exception:
            return {"status": "Dhan unavailable · check network and credentials. Retrying automatically"}

    def resolve(self, symbol):
        """Resolve an unambiguous NSE cash instrument."""
        import csv
        import httpx
        from io import StringIO
        from time import monotonic
        if not self.sdk:
            raise ValueError("Connect Dhan or select DEMO for synthetic replay")
        if monotonic() >= getattr(self, "expires", 0):
            response = httpx.get(self.sdk.COMPACT_CSV_URL, timeout=15)
            response.raise_for_status()
            master = {}
            for row in csv.DictReader(StringIO(response.content.decode("utf-8-sig"))):
                if row["SEM_EXM_EXCH_ID"] == "NSE" and row["SEM_SEGMENT"] == "E":
                    master.setdefault(row["SEM_TRADING_SYMBOL"].strip(), set()).add(row["SEM_SMST_SECURITY_ID"])
            self.master, self.expires = master, monotonic()+21600
        ids = self.master.get(symbol, set())
        if len(ids) != 1:
            raise ValueError("Unknown or ambiguous NSE symbol")
        return next(iter(ids))

    def history(self, symbol, start, end):
        security = self.resolve(symbol)
        return self.read("intraday_minute_data", security, self.sdk.NSE, "EQUITY",
                         str(start), str(end), 1)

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
        from time import monotonic
        if not account.get("Holdings"):
            return
        if monotonic()>=getattr(self,"history_due",0):
            self.history_due = monotonic()+1800
            today = now_ist().date()
            fields = BOOKS["Trades"][1].split()
            rows = self.read("get_trade_history",str(today-timedelta(days=29)),str(today),0)
            self.recent_trades = [{k:r.get(k) for k in fields} for r in rows if isinstance(r,dict)]
        account["RecentTrades"] = getattr(self,"recent_trades",[])
