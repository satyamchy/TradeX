"""Read-only data adapters. No order or LLM interface is exposed here."""
import csv
from datetime import timedelta
from io import StringIO
from pathlib import Path
from threading import Lock
from time import monotonic, sleep, time
from typing import Protocol

from app.trading.nifty50 import NIFTY50_SYMBOLS
from app.trading.nse_session import now_ist
from ..market import aggregate

ARCHIVES = ("https://www.niftyindices.com/IndexConstituent/",
            "https://nsearchives.nseindia.com/content/indices/",
            "https://archives.nseindia.com/content/indices/")


def parse_index(raw, n):
    result = {}
    for line in csv.DictReader(StringIO(raw.decode("utf-8-sig"))):
        symbol = line["Symbol"].strip()
        if line.get("Series","EQ").strip() == "EQ":
            result[symbol] = dict(symbol=symbol,company=line["Company Name"].strip(),
                                  sector=line["Industry"].strip() or None)
    if len(result) != n:
        raise ValueError("Incomplete index")
    return result


class Universe:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.lock = Lock()
        self.failed = {}

    def load(self, n):
        from curl_cffi import requests
        path = self.folder/f"nifty{n}.csv"
        with self.lock:
            cached = None
            if path.exists():
                try:
                    cached = parse_index(path.read_bytes(),n)
                    if time()-path.stat().st_mtime < 86400:
                        return cached,"NSE Indices · cached"
                except (ValueError,KeyError):
                    pass
            if monotonic() >= self.failed.get(n,0):
                for base in ARCHIVES:
                    try:
                        r = requests.get(base+f"ind_nifty{n}list.csv",timeout=8,impersonate="chrome")
                        r.raise_for_status()
                        stocks = parse_index(r.content,n)
                        path.write_bytes(r.content)
                        return stocks,"NSE Indices"
                    except Exception:
                        continue
                self.failed[n] = monotonic()+120
            if cached:
                return cached,"NSE Indices · stale cached membership"
            raise ValueError(f"Nifty {n} constituent download failed. Retry or use a watchlist.")

    def search(self, term):
        term = term.upper().strip()
        if not term:
            return []
        stocks = {s:dict(symbol=s,company="",sector=None) for s in NIFTY50_SYMBOLS}
        for n in (500,100):
            try:
                stocks.update(self.load(n)[0])
                break
            except ValueError:
                continue
        matches = [r for s,r in stocks.items() if term in s or term in r["company"].upper()]
        return sorted(matches,key=lambda r:(not r["symbol"].startswith(term),r["symbol"]))[:20]


class Provider(Protocol):
    def fetch(self, symbols:list[str], minutes:int) -> dict[str,list[dict]]: ...


class Yahoo:
    """yfinance batches use at most three concurrent ticker workers."""
    def fetch(self, symbols, minutes):
        import yfinance as yf
        names = {s:("^NSEI" if s=="NIFTY_INDEX" else s+".NS") for s in symbols}
        frame = yf.download(list(names.values()),interval=f"{minutes}m",period="1mo",
                            auto_adjust=False,progress=False,threads=3,group_by="ticker",
                            timeout=10,multi_level_index=True)
        out = {}
        for s,name in names.items():
            if name not in frame.columns.get_level_values(0):
                continue
            data = frame[name][["Open","High","Low","Close","Volume"]].dropna()
            if data.empty or data.index.tz is None:
                continue
            out[s] = [dict(time=int(t.timestamp()),open=float(o),high=float(h),low=float(l),
                           close=float(c),volume=float(v)) for t,o,h,l,c,v in data.itertuples()]
        return out


class Dhan:
    def __init__(self, market):
        self.market = market
        self.ids = {}

    def fetch(self, symbols, minutes):
        end = now_ist().date()+timedelta(days=1)
        out = {}
        for symbol in symbols:
            if symbol=="NIFTY_INDEX":
                continue
            with self.market.lock:
                broker = self.market.broker
                self.ids[symbol] = broker.resolve(symbol)
                data = broker.history(symbol,end-timedelta(days=20),end)
            out[symbol] = aggregate(data,minutes,now_ist().timestamp())
            sleep(.3)
        return out


class Cached:
    def __init__(self, provider):
        self.provider = provider
        self.data = {}
        self.calls = 0
        self.retries = 0

    def fetch(self, symbols, minutes, stop):
        rows = {}
        for s in symbols:
            stamp, saved = self.data.get((minutes,s),(-100,[]))
            if monotonic()-stamp<90:
                rows[s] = saved
        for attempt in range(2):
            missing = [s for s in symbols if s not in rows]
            if not missing or stop.is_set():
                break
            if attempt:
                self.retries += 1
                if stop.wait(2):
                    break
            self.calls += 1
            try:
                loaded = self.provider.fetch(missing,minutes)
            except Exception:
                continue
            for s,bars in loaded.items():
                if bars:
                    if len(self.data)>=520:
                        self.data.pop(next(iter(self.data)))
                    self.data[minutes,s] = monotonic(),bars
                    rows[s] = bars
        return rows
