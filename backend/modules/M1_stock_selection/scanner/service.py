"""One cancellable scan per desk. Progress is exposed through the shared WebSocket."""
import asyncio
from collections import Counter
from datetime import datetime
import logging
from threading import Event, Lock, Thread
from time import monotonic
from uuid import uuid4

from utils.nse_session import now_ist
from modules.M1_stock_selection.scanner.providers import Cached, Dhan, Universe
from modules.M2_tradingagents.analysis.history import Yahoo
from models.scan import Store
from config.settings import ROOT
from modules.M1_stock_selection.scanner.indicators import describe, benchmark, freshness
from modules.M1_stock_selection.scanner.ranking import rank, assess, discovery_result
from modules.M1_stock_selection.scanner.news import start_news, collect_news, evidence

log = logging.getLogger(__name__)


class Scanner:
    def __init__(self,paper,market):
        self.store = Store(paper)
        self.index = Universe(ROOT / "data")
        self.providers = {"Yahoo":Cached(Yahoo()),"Dhan":Cached(Dhan(market))}
        self.guard = Lock()
        self.submissions = Lock()
        self.cancel = Event()
        self.current = None
        self.thread = None

    def start(self,q):
        if not self.store.paper.agent_enabled("discovery"):
            raise RuntimeError("Discovery paused in Activity > Agents")
        with self.guard:
            if self.thread and self.thread.is_alive():
                raise RuntimeError("A scan is already running")
            if q.refresh:
                for adapter in self.providers.values():
                    adapter.data.clear()
            self.providers["Dhan"].provider.refresh = q.refresh
            self.cancel.clear()
            self.current = dict(id=uuid4().hex,status="RUNNING",stage="Loading stock universe",
                started=now_ist().isoformat(),config=q.model_dump(),elapsed=0,progress=0,
                total=0,processed=0,successful=0,failures=0,selected=0,forwarded=0,
                calls=0,retries=0,events=[])
            self.clock = monotonic()
            self.store.save(self.current)
            self.thread = Thread(target=self.run,args=(q,),daemon=True)
            self.thread.start()
            return self.current.copy()

    def stop(self,key):
        with self.guard:
            if not self.current or key!=self.current["id"] or self.current["status"]!="RUNNING":
                raise KeyError(key)
            self.cancel.set()
            return {"status":"Stopping after current batch"}

    def update(self,stage,progress,**fields):
        prev = self.current
        events = prev["events"]
        if stage not in events:
            events = [*events,stage]
        self.current = dict(prev,stage=stage,progress=progress,events=events,
                            elapsed=round(monotonic()-self.clock,1),**fields)

    def record(self,action,**fields):
        self.store.paper.record(dict(at=now_ist().isoformat(timespec="seconds"),
                                      module="M1",action=action,**fields))

    def run(self,q):
        rows,charts = [],{}
        key = self.current["id"]
        mode = {"DHAN":"Dhan","YAHOO_FINANCE":"Yahoo"}.get(q.provider,q.provider)
        actual = "Dhan" if mode=="AUTO" else mode
        provider = self.providers[actual]
        initial,retries = provider.calls,provider.retries
        try:
            self.update("Loading stock universe",1)
            self.record("Scan started",scanId=key,provider=q.provider)
            tasks = start_news(now_ist()) if q.news else []
            universe,source = {},"Manual list"
            if q.mode!="MANUAL" and q.universe!="Watchlist":
                universe,source = self.index.load(int(q.universe.split()[-1]))
            if q.mode!="AUTOMATIC" or q.universe=="Watchlist":
                known = {}
                if (self.index.folder/"nifty500.csv").exists():
                    try:
                        known = self.index.load(500)[0]
                    except ValueError:
                        pass
                for s in q.symbols:
                    universe.setdefault(s,known.get(s,dict(symbol=s,company=None,sector=None)))
            if q.sector.strip():
                universe = {s:r for s,r in universe.items() if q.sector.strip().casefold() in (r.get("sector") or "").casefold()}
            names = list(universe)
            total = len(names)
            self.update("Fetching market data",4,total=total,membership=source)
            if actual=="Dhan" and not provider.provider.market.broker.session and not provider.provider.market.broker.sdk:
                if mode=="AUTO":
                    actual,provider="Yahoo",self.providers["Yahoo"]
                    initial,retries=provider.calls,provider.retries
                else:
                    raise ValueError("Dhan candle read denied. Check the token and market data subscription.")
            reference = {}
            size = 10 if actual=="Yahoo" else 1
            failures = 0
            for offset in range(0,total,size):
                if self.cancel.is_set():
                    break
                batch = names[offset:offset+size]
                requested = batch+["NIFTY_INDEX"] if offset==0 and actual=="Yahoo" else batch
                self.update("Fetching market data",5+int(80*offset/total))
                try:
                    data = provider.fetch(requested,q.minutes,self.cancel)
                except PermissionError:
                    if mode!="AUTO" or actual!="Dhan":
                        raise ValueError("Dhan candle read denied. Check the token and market data subscription.") from None
                    actual,provider="Yahoo",self.providers["Yahoo"]
                    initial,retries=provider.calls,provider.retries
                    data = provider.fetch(requested,q.minutes,self.cancel)
                self.update("Processing "+actual,self.current["progress"],provider=actual)
                now = now_ist()
                if "NIFTY_INDEX" in data:
                    try:
                        reference = benchmark(data["NIFTY_INDEX"],q.minutes,now)
                    except ValueError:
                        pass
                for symbol in batch:
                    if self.cancel.is_set():
                        break
                    self.update("Calculating indicators",5+int(80*len(rows)/total))
                    row = dict(universe[symbol],provider=actual,exchange="NSE",scanId=key,
                               minutes=q.minutes,horizon=q.horizon,selected=False,module2="Not sent",
                               securityId=getattr(provider.provider,"ids",{}).get(symbol))
                    try:
                        if symbol not in data:
                            raise ValueError("No candles returned")
                        row["fetchedAt"] = provider.data[q.minutes,symbol][0]
                        values,bars = describe(data[symbol],q.minutes,now)
                        row.update(values)
                        charts[symbol] = bars
                    except ValueError as exc:
                        failures += 1
                        row.update(reason=str(exc),module2="Unavailable")
                    rows.append(row)
                    self.update("Calculating indicators",5+int(80*len(rows)/total),processed=len(rows),
                                successful=len(rows)-failures,failures=failures,
                                calls=provider.calls-initial,retries=provider.retries-retries)
                if len(rows)>=20 and failures==len(rows):
                    self.store.save(self.current,rows,charts)
                    raise ValueError("Provider returned no usable history for 20 stocks. Check access or retry later.")
            if self.cancel.is_set():
                self.update("Stopped",self.current["progress"],status="STOPPED")
                self.store.save(self.current)
                return
            self.update("Applying screening conditions",87)
            if q.maxSpreadPct is not None or q.minEps is not None:
                self.providers["Dhan"].provider.enrich(rows,q,self.cancel)
            events,partial = collect_news(tasks,now_ist(),q.horizon)
            with self.store.paper.transaction() as db:
                wallet = db.wallet("NSE")
            for row in rows:
                if "price" in row:
                    assess(row,wallet,q)
                    row["news"] = evidence(row,events)
            rows = rank(rows,q,reference)
            for row in rows:
                if "price" in row:
                    row["discovery"] = discovery_result(row,q)
            self.current = dict(self.current,newsUnavailable=partial,newsCount=len(events))
            self.update("Ranking stocks",91)
            picked = [r for r in rows if r["selected"]]
            rejected = Counter(r["reason"] for r in rows if not r["selected"])
            self.update("Selecting candidates",95,selected=len(picked),rejected=len(rows)-len(picked),
                        reasons=dict(rejected),benchmark=bool(reference))
            self.store.save(self.current,rows,charts)
            if q.forward and picked and self.store.paper.controls["ai_analysis"] and not self.cancel.is_set():
                self.update("Forwarding candidates to Module 2",97)
                targets = [r["symbol"] for r in picked if r["qualifies"] and
                           r["freshness"]=="Delayed / unverified"][:q.forward]
                if not targets:
                    self.current = dict(self.current,note="Auto-forward skipped. Only current-session qualifying matches are eligible.")
                if targets:
                    self.forward(key,targets,automatic=True)
            status = "COMPLETED" if picked else "NO_MATCHES"
            if total and failures==total:
                status = "FAILED"
            if self.cancel.is_set():
                status = "STOPPED"
            self.update(status,100,status=status)
        except Exception as exc:
            log.exception("Scanner %s failed",key)
            self.update("Failed",self.current["progress"],status="FAILED",
                        error=str(exc) if isinstance(exc,ValueError) else "Scan failed. Check server logs.")
        finally:
            self.current = dict(self.current,finished=now_ist().isoformat())
            self.store.save(self.current)
            with self.store.paper.transaction() as db:
                db.event("discovery",None,key,dict(module="M1",agent="StockDiscoveryAgent",action="Scan "+self.current["status"],
                    scan_id=key,status=self.current["status"],ms=round(self.current["elapsed"]*1000),
                    selected=self.current["selected"],failures=self.current["failures"],provider=actual))
            self.record(self.current["status"],scanId=key,selected=self.current["selected"],
                        failures=self.current["failures"],seconds=self.current["elapsed"])

    def forward(self,key,symbols,automatic=False):
        if not self.store.paper.controls["ai_analysis"]:
            if automatic:
                return
            raise ValueError("AI analysis disabled in Profile")
        from modules.M1_stock_selection.scanner.analysis import analyse
        with self.submissions:
            status = self.store.get(key)
            if not automatic and status["status"] not in ("COMPLETED","NO_MATCHES"):
                raise ValueError("Wait for a completed scan")
            rows = {r["symbol"]:r for r in self.store.rows(key)}
            items = [rows[s] for s in dict.fromkeys(symbols)]
            if not all(r["selected"] for r in items):
                raise ValueError("Only shortlisted stocks can be analysed")
            batch = [r["discovery"] for r in items if not r.get("analysis") and
                     r.get("discovery",{}).get("recommended_analysis_mode")=="AI_ASSISTED" and
                     datetime.fromisoformat(r["discovery"]["expiry"])>=now_ist()]
            review = None
            if batch and not (automatic and self.cancel.is_set()):
                from types import SimpleNamespace
                from modules.M2_tradingagents.analysis.research import analyse as research
                try:
                    review = research(SimpleNamespace(paper=self.store.paper),SimpleNamespace(
                        kind="discovery",key=uuid4().hex,journey=key,symbol=None,evidence=batch))["output"]["report"]
                except Exception:
                    review = "AI review unavailable. Technical validation only."
            for row in items:
                if not self.store.paper.controls["ai_analysis"] or (automatic and self.cancel.is_set()):
                    break
                if row.get("analysis"):
                    continue
                state = freshness(datetime.fromisoformat(row["timestamp"]),now_ist(),row["minutes"])
                expired = row.get("discovery") and datetime.fromisoformat(row["discovery"]["expiry"])<now_ist()
                if expired or state=="Stale" or (automatic and state!="Delayed / unverified"):
                    row["module2"] = "Expired · rescan"
                else:
                    try:
                        row["analysis"] = asyncio.run(analyse(self.store,row,review))
                        row["module2"] = "Completed"
                    except Exception:
                        log.exception("Local technical analysis failed for %s",row["symbol"])
                        row["module2"] = "Failed · see server log"
                self.store.update(key,row)
                self.record(row["module2"],scanId=key,symbol=row["symbol"],
                            analysisId=row.get("analysis",{}).get("id"))
            count = sum("analysis" in r for r in rows.values())
            status["forwarded"] = count
            self.store.save(status)
            if self.current and self.current["id"]==key:
                self.current = dict(self.current,forwarded=count)
            return {"rows":items,"forwarded":count}
