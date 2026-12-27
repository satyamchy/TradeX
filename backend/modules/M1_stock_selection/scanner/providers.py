"""Read-only data adapters. No order or LLM interface is exposed here."""
import csv
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from threading import Lock
from time import monotonic, sleep
from typing import Protocol

from utils.nifty50 import NIFTY50_SYMBOLS
from utils.nse_session import now_ist

ARCHIVES = ("https://www.niftyindices.com/IndexConstituent/",
            "https://nsearchives.nseindia.com/content/indices/",
            "https://archives.nseindia.com/content/indices/")


def parse_index(raw, n):
    result = {}
    members = set()
    for line in csv.DictReader(StringIO(raw.decode("utf-8-sig"))):
        symbol = line["Symbol"].strip()
        if not symbol or symbol in members:
            raise ValueError("Invalid or duplicate index symbol")
        members.add(symbol)
        if line.get("Series","EQ").strip() == "EQ":
            result[symbol] = dict(symbol=symbol,company=line["Company Name"].strip(),
                                  sector=line["Industry"].strip() or None)
    if len(members) != n or not result:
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


class Dhan:
    def __init__(self, market):
        self.market = market
        self.ids = {}

    def enrich(self, rows, profile, stop):
        targets = [r for r in rows if r.get("securityId") and r.get("price") and r["provider"]=="Dhan"]
        if not targets or stop.is_set():
            return
        if profile.maxSpreadPct is not None:
            try:
                spreads = self.market.broker.cash_spreads([r["securityId"] for r in targets])
                for row in targets:
                    row["spreadPct"] = spreads.get(str(row["securityId"]))
            except (OSError,KeyError,TypeError,ValueError):
                pass
        if profile.minEps is not None:
            for row in targets:
                if stop.is_set():
                    break
                try:
                    row["eps"] = self.market.broker.cash_eps(row["securityId"],profile.refresh)
                except OSError:
                    break
                except (TypeError,ValueError,KeyError):
                    continue
                sleep(.21)

    def fetch(self, symbols, minutes):
        end = now_ist().date()+timedelta(days=1)
        out = {}
        for symbol in symbols:
            if symbol=="NIFTY_INDEX":
                continue
            result = self.market.history.read(symbol,end-timedelta(days=20),end,minutes,mode="DHAN",refresh=getattr(self,"refresh",False))
            self.ids[symbol] = self.market.broker.resolve(symbol)
            out[symbol] = result["bars"]
            sleep(.21)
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
            if saved and (now_ist()-datetime.fromisoformat(stamp)).total_seconds()<minutes*60:
                rows[s] = saved
        missing = [s for s in symbols if s not in rows]
        if missing and not stop.is_set():
            self.calls += 1
            try:
                loaded = self.provider.fetch(missing,minutes)
            except PermissionError:
                raise
            except Exception:
                return rows
            for s,bars in loaded.items():
                if bars:
                    if len(self.data)>=520:
                        self.data.pop(next(iter(self.data)))
                    self.data[minutes,s] = now_ist().isoformat(timespec="seconds"),bars
                    rows[s] = bars
        return rows
