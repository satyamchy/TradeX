"""Read-only Dhan adapter. Only allowlisted fields leave the server."""
import os
from dhanhq import dhanhq
from app.trading.nse_session import now_ist

BOOKS = {
    "Orders": ("get_order_list", "orderId tradingSymbol transactionType quantity filledQty price averageTradedPrice orderStatus updateTime"),
    "Positions": ("get_positions", "tradingSymbol netQty costPrice buyAvg sellAvg realizedProfit unrealizedProfit productType"),
    "Holdings": ("get_holdings", "tradingSymbol totalQty availableQty avgCostPrice isin"),
    "Trades": ("get_trade_book", "orderId tradingSymbol transactionType tradedQuantity tradedPrice exchangeTime"),
}


class DhanBroker:
    """One SDK session shared by all local browser tabs."""

    def __init__(self):
        client, token = os.getenv("DHAN_CLIENT_ID"), os.getenv("DHAN_ACCESS_TOKEN")
        self.sdk = dhanhq(client, token) if client and token else None
        if self.sdk:
            self.sdk.timeout = 5

    def read(self, method: str, *args):
        result = getattr(self.sdk, method)(*args)
        if result.get("status") != "success":
            details = str(result.get("remarks")).lower()
            if any(x in details for x in ("token", "auth", "dh-901", "401")):
                raise PermissionError
            if "429" in details or "rate limit" in details:
                raise BlockingIOError
            raise ConnectionError
        return result["data"]

    def account(self) -> dict:
        """Validate credentials with funds and independently refresh each book."""
        if not self.sdk:
            return {"status": "Offline · set DHAN_CLIENT_ID and DHAN_ACCESS_TOKEN in backend/.env and restart"}
        try:
            data = self.read("get_fund_limits")
            result = dict(status="Connected", synced=now_ist().isoformat(timespec="seconds"),
                          available=data.get("availabelBalance", data.get("availableBalance")),
                          used=data.get("utilizedAmount"))
            for name, (method, fields) in BOOKS.items():
                try:
                    result[name] = [{k: row.get(k) for k in fields.split()} for row in self.read(method)]
                except (PermissionError, BlockingIOError):
                    raise
                except Exception:
                    result[name] = None
            return result
        except PermissionError:
            return {"status": "Authentication failed · replace the Dhan token in backend/.env and restart"}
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

