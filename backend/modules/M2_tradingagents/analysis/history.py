"""Exchange-local candle adapters for research only."""
from datetime import datetime, time, timedelta
from math import isfinite
from utils.nse_session import IST, now_ist
from modules.M4_execution.gateways.dhan_service import CANDLE_DENIED, Denied, SingleFlight

FIELDS = ("time", "open", "high", "low", "close", "volume")
MODES = {"Yahoo":"YAHOO_FINANCE", "Dhan":"DHAN"}


def ticker(symbol, exchange):
    if symbol == "NIFTY_INDEX" and exchange == "NSE":
        return "^NSEI"
    suffix = {"NSE":".NS", "BSE":".BO"}[exchange]
    root = symbol.strip().upper().removesuffix(suffix)
    if not root or root.isdigit() or root.endswith((".NS",".BO")):
        raise ValueError("Use a matching Yahoo exchange ticker")
    return root + suffix


def yahoo(symbols, minutes, start, end, exchange="NSE"):
    import yfinance as yf
    today = now_ist().date()
    if minutes != 1440 and (today-start).days > 60:
        raise ValueError("Yahoo intraday history is limited to recent dates (up to 60 days)")
    if minutes == 1 and (end-start).days > 8:
        raise ValueError("Select a recent window of at most 8 days for Yahoo 1m data")
    names = {s:ticker(s,exchange) for s in symbols}
    frame = yf.download(list(names.values()), interval="1d" if minutes == 1440 else f"{minutes}m",
                        start=str(start), end=str(end), auto_adjust=False, progress=False,
                        threads=False, group_by="ticker", timeout=12, multi_level_index=True)
    result = {}
    if frame is None or frame.empty:
        return result
    for symbol, name in names.items():
        series = frame
        if frame.columns.nlevels > 1:
            levels = [i for i in range(frame.columns.nlevels) if name in frame.columns.get_level_values(i)]
            if not levels:
                continue
            series = frame.xs(name, axis=1, level=levels[0])
        elif len(names) != 1:
            continue
        series = series.rename(columns=lambda col: str(col).strip().lower())
        rows = []
        for stamp,o,h,l,c,v in series[list(FIELDS[1:])].dropna().itertuples(name=None):
            if stamp.tzinfo is None and minutes != 1440:
                raise ValueError("Yahoo intraday timestamps lack a timezone")
            stamp = stamp.astimezone(IST) if stamp.tzinfo else datetime.combine(stamp.date(), time(), IST)
            rows.append(dict(zip(FIELDS,(int(stamp.timestamp()),o,h,l,c,v))))
        result[symbol] = rows
    return result


def normalize(rows, start, end, minutes, base, now):
    groups, seen = {}, {}
    for row in rows:
        stamp = float(row["time"])
        if not stamp.is_integer():
            raise ValueError("Invalid candle timestamp")
        moment = datetime.fromtimestamp(stamp, IST)
        if not start <= moment.date() < end:
            continue
        if minutes == 1440:
            if moment.date() >= now.date():
                continue
            stamp = int(datetime.combine(moment.date(), time(), IST).timestamp())
            bucket = stamp
        else:
            offset = moment.hour*60 + moment.minute - 555
            if (not 0 <= offset < 375 or moment.second or offset % base
                    or offset + base > 375 or stamp + base*60 > now.timestamp()):
                continue
            bucket = int(stamp - offset % minutes * 60)
        values = tuple(float(row[k]) for k in FIELDS[1:])
        o,h,l,c,v = values
        if not all(map(isfinite,values)) or not 0 < l <= min(o,c) <= max(o,c) <= h or v < 0:
            raise ValueError("Invalid OHLCV")
        if stamp in seen and seen[stamp] != values:
            raise ValueError("Conflicting duplicate candles")
        seen[stamp] = values
        groups.setdefault(bucket,{})[stamp] = values
    bars = []
    for stamp, parts in sorted(groups.items()):
        if len(parts) != minutes // base:
            continue
        values = [parts[k] for k in sorted(parts)]
        bars.append(dict(time=stamp, open=values[0][0], high=max(x[1] for x in values),
                         low=min(x[2] for x in values), close=values[-1][3], volume=sum(x[4] for x in values)))
    if not bars:
        raise ValueError("No completed candles in the selected range")
    return bars


class Yahoo:
    def fetch(self, symbols, minutes, start=None, end=None, exchange="NSE"):
        end = end or now_ist().date()+timedelta(days=1)
        return yahoo(symbols,minutes,start or end-timedelta(days=30),end,exchange)


class History:
    def __init__(self, broker):
        self.broker = broker
        self.cache = SingleFlight(48)

    def read(self, symbol, start, end, minutes, *, mode="AUTO", exchange="NSE", refresh=False):
        """Dates are half-open. The UI translates an inclusive end date once."""
        mode = MODES.get(mode, mode)
        if mode not in ("AUTO","DHAN","YAHOO_FINANCE") or exchange not in ("NSE","BSE"):
            raise ValueError("Invalid historical provider or exchange")
        if minutes not in (1,5,15,25,30,60,1440) or start >= end or end > now_ist().date()+timedelta(days=1):
            raise ValueError("Invalid candle interval or range")
        if minutes != 1440 and (end-start).days > 90:
            raise ValueError("Request up to 90 days of intraday data at a time")
        key = (mode, exchange, symbol, start, end, minutes)
        def fetch():
            denied = False
            actual = "DHAN"
            base = 5 if minutes == 30 else minutes
            if mode != "YAHOO_FINANCE":
                try:
                    data = self.broker.history(symbol,start,end,base,exchange)
                    rows = [dict(zip(FIELDS, values)) for values in zip(
                        *(data[k] for k in ("timestamp", *FIELDS[1:])), strict=True)]
                except Exception as exc:
                    if not isinstance(exc, PermissionError) and CANDLE_DENIED not in str(exc):
                        raise
                    if mode == "DHAN":
                        if str(exc) == "Authentication failed":
                            raise Denied("Authentication failed") from None
                        raise Denied(CANDLE_DENIED) from None
                    denied = True
            if denied or mode == "YAHOO_FINANCE":
                actual = "YAHOO_FINANCE"
                base = 5 if minutes in (25,30) else minutes
                try:
                    rows = Yahoo().fetch([symbol],base,start,end,exchange).get(symbol,[])
                    if not rows:
                        raise ValueError("Yahoo returned no history. Check symbol, interval and availability.")
                except Exception as exc:
                    reason = str(exc) if isinstance(exc,ValueError) and str(exc).startswith(("Yahoo","Select a recent","Use a matching")) else "Yahoo history unavailable"
                    raise ValueError((CANDLE_DENIED+" " if denied else "")+reason) from None
            now = now_ist()
            bars = normalize(rows,start,end,minutes,base,now)
            return dict(symbol=symbol, exchange=exchange, minutes=minutes, bars=bars,
                        source="Dhan" if actual=="DHAN" else "Yahoo Finance · delayed / unverified",
                        provider=actual, requested=mode, fetchedAt=now.isoformat(timespec="seconds"),
                        fallback=CANDLE_DENIED if denied else None, resampled=minutes!=base,
                        coverage=dict(first=bars[0]["time"],last=bars[-1]["time"],count=len(bars)))
        return self.cache.read(key,fetch,refresh=refresh)
