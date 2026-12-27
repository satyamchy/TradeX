"""No provider network, model calls or broker writes."""
from datetime import datetime,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch
from test_auth import authenticated
from main import app
from modules.M1_stock_selection.scanner.indicators import describe
from schemas.m1_discovery_schema import Profile
from modules.M1_stock_selection.scanner.providers import Cached,parse_index
from modules.M1_stock_selection.scanner.ranking import rank
from utils.nse_session import IST

NOW = datetime(2026,12,18,10,15,tzinfo=IST)
HEADERS = {"X-TradeX":"local"}


def candles():
    rows = []
    for d in range(5):
        start = (NOW-timedelta(days=4-d)).replace(hour=9,minute=15)
        for i in range(75 if d<4 else 13):
            p = 200 if d<4 else 200+.32*i+(.45 if i%2 else -.45)
            rows.append(dict(time=int(start.timestamp())+300*i,open=p,high=p+1,
                             low=p-1,close=p,volume=10000 if d<4 else 20000))
    return rows


class Fixture:
    def __init__(self):
        self.ready = Event()
        self.ready.set()

    def fetch(self,names,minutes):
        self.ready.wait(3)
        return {s:candles() for s in names if s!="BAD"}


class ScannerTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.enterContext(patch.dict("os.environ",TRADEX_LEDGER=str(self.path/"desk.db"),DHAN_ACCESS_TOKEN=""))
        self.enterContext(patch("modules.M1_stock_selection.scanner.service.now_ist",return_value=NOW))
        self.c = self.enterContext(authenticated(app,headers=HEADERS))
        self.s = next(iter(app.state.desks.items.values())).scanner
        self.fake = Fixture()
        self.s.providers["Yahoo"] = Cached(self.fake)
        self.s.index.load = lambda n:({s:dict(symbol=s,company="Alpha "+s,sector="Tech")
                                       for s in ("AAA","BBB","CCC")},"fixture")

    def scan(self,**args):
        response = self.c.post("/api/v1/scanner/run",json=args)
        self.assertEqual(response.status_code,200,response.text)
        key = response.json()["id"]
        self.s.thread.join(15)
        status = self.c.get(f"/api/v1/scanner/{key}/status")
        self.assertEqual(status.status_code, 200, status.text)
        self.assertEqual(status.json()["id"], key)
        return self.c.get(f"/api/v1/scanner/{key}/results").json()

    def test_news_contradictions_and_batch_forward(self):
        headlines = [dict(title="Alpha AAA "+text,url="https://news.google.com/"+str(i),
                          published=NOW.isoformat(),publisher="reuters.com")
                     for i,text in enumerate(("wins order","denies order"))]
        future = dict(headlines[0],title="Alpha AAA future",url="future",
                      published=(NOW+timedelta(hours=1)).isoformat())
        with patch("modules.M1_stock_selection.scanner.news.news_search",return_value=headlines+[future]), \
             patch("modules.M2_tradingagents.analysis.research.analyse",
                   return_value={"output":{"report":"Conflicting claims"}}) as review:
            data=self.scan(momentum=False,news=True,analysisMode="AI_ASSISTED",forward=3)
        self.assertEqual(data["scan"]["selected"],1)
        self.assertEqual(data["scan"]["forwarded"],1)
        row=data["rows"][0]
        self.assertEqual(len(row["discovery"]["news_evidence"]),2)
        self.assertEqual(row["analysis"]["reports"]["batchReview"],"Conflicting claims")
        review.assert_called_once()

    def test_news_failure_and_funds(self):
        with patch("modules.M1_stock_selection.scanner.news.news_search",side_effect=TimeoutError):
            data=self.scan(news=True,unusual=True)
        self.assertTrue(data["scan"]["newsUnavailable"])
        self.assertEqual(data["scan"]["selected"],3)
        data=self.scan(mode="MANUAL",symbols=["AAA","AAA"],capitalLimit=300,lotSize=2)
        self.assertEqual(data["scan"]["status"],"NO_MATCHES")
        self.assertEqual(len(data["rows"]),1)
        self.assertEqual(data["rows"][0]["discovery"]["affordability_status"],"INSUFFICIENT")

    def test_profile_jobs_claim_once(self):
        from modules.M1_stock_selection.discovery import start_due_profile
        for horizon in ("SWING","SHORT_TERM"):
            profile=Profile(horizon=horizon,scheduleAt="10:15")
            self.assertEqual(sum(profile.weights.values()),100)
            self.s.store.profiles(horizon,profile)
        with patch.object(self.s,"start",return_value=True) as start:
            self.assertTrue(start_due_profile(self.s,NOW))
            self.assertTrue(start_due_profile(self.s,NOW))
            self.assertIsNone(start_due_profile(self.s,NOW))
            self.assertEqual(start.call_count,2)

    def test_optional_dhan_filters(self):
        from modules.M4_execution.gateways.desk_broker import DhanBroker
        from unittest.mock import Mock
        broker=DhanBroker()
        depth=dict(buy=[dict(price=99)],sell=[dict(price=101)])
        broker.api.read=Mock(side_effect=[{"data":{"NSE_EQ":{"1":{"depth":depth}}}},
                                         {"securityId":"1","data":{"CO":{"EPS":"4.2"}}}])
        self.assertEqual(broker.cash_spreads(["1","2"]),{"1":2})
        self.assertEqual(broker.cash_eps("1"),4.2)
        self.assertEqual(self.scan(unusual=True,minEps=1)["scan"]["status"],"NO_MATCHES")

    def test_technical_without_ai_and_manual_research(self):
        self.s.store.paper.controls["ai_analysis"]=False
        with patch("modules.M2_tradingagents.analysis.research.analyse") as ai:
            data=self.scan(unusual=True,forward=2)
            self.assertEqual(data["scan"]["forwarded"],2)
            report=data["rows"][0]["analysis"]
            self.assertEqual(report["analysis_mode"],"TECHNICAL")
            self.assertEqual(report["correlation_id"],data["scan"]["id"])
            self.assertIn("recommendation",report)
            with patch.object(self.s.market.history,"read",return_value={"bars":candles(),"provider":"DHAN"}), \
                 patch("modules.M2_tradingagents.analysis.assessment.now_ist",return_value=NOW):
                response=self.c.post("/api/v1/m2/analysis",json={"symbol":"AAA"})
                self.assertEqual(response.status_code,200,response.text)
                self.assertEqual(response.json()["symbol"],"AAA")
            ai.assert_not_called()

    def test_individual_batch_findings(self):
        import json
        findings=[dict(symbol=s,summary="Only "+s) for s in ("BBB","AAA")]
        with patch("modules.M2_tradingagents.analysis.research.analyse",
                   return_value={"output":{"report":json.dumps(findings)}}) as ai:
            data=self.scan(unusual=True,forward=3,analysisMode="AI_ASSISTED")
            rows=data["rows"]
            self.assertEqual(rows[0]["analysis"]["finding"]["summary"],"Only AAA")
            self.assertEqual(rows[1]["analysis"]["finding"]["summary"],"Only BBB")
            self.assertIsNone(rows[2]["analysis"]["finding"])
            self.s.forward(data["scan"]["id"],["AAA","BBB"])
            ai.assert_called_once()

    def test_independent_rejection_and_expired_evidence(self):
        from modules.M1_stock_selection.scanner.analysis import brief
        from modules.M2_tradingagents.analysis.assessment import assess, analyze_batch
        from modules.M3_decision_engine.decision import load_assessment
        data=self.scan(mode="MANUAL",symbols=["AAA"])
        request=brief(data["rows"][0],NOW)
        request.discovery.technical_indicators["trend"]=-1
        self.assertEqual(assess(request,NOW).recommendation,"REJECT")
        with patch.object(self.s.market.history,"read",side_effect=TimeoutError) as read:
            reports=analyze_batch(self.s.store,self.s.market,[request],{},lambda:NOW+timedelta(hours=1))
            read.assert_called_once()
        result=load_assessment(self.s.store.paper,request.analysis_id)
        self.assertEqual(result.recommendation,"REJECT")
        self.assertIsNone(result.suggested_entry)
        self.assertEqual(reports["AAA"][1]["data_freshness"],"STALE")

    def test_deep_research_reuses_market_and_checks_company(self):
        data=self.scan(mode="MANUAL",symbols=["AAA"])
        row=data["rows"][0]
        from modules.M1_stock_selection.scanner.analysis import brief
        from modules.M2_tradingagents.analysis.assessment import analyze_batch
        request=brief(row,NOW,"DEEP_RESEARCH")
        request.discovery.market_snapshot.update(provider="Dhan",company="Alpha AAA")
        request.discovery.security_id="42"
        self.s.store.paper.controls["ai_analysis"]=False
        event=dict(title="Alpha AAA denies order",published=NOW.isoformat(),publisher="reuters.com",
                   url="https://news.google.com/example")
        with patch.object(self.s.market.history,"read") as read, \
             patch.object(self.s.market.broker,"resolve",return_value="42"), \
             patch.object(self.s.market.broker,"cash_company",return_value={"EPS":"4","INDUSTRY":"Textiles"}), \
             patch("modules.M1_stock_selection.scanner.news.news_search",return_value=[event]):
            result=analyze_batch(self.s.store,self.s.market,[request],{},lambda:NOW)["AAA"][1]
            read.assert_not_called()
        self.assertEqual(result["evidence"]["market_snapshot"]["eps"],4)
        self.assertIn("Disputed event requires confirmation",result["risks"])
        self.assertNotEqual(result["recommendation"],"CONSIDER_LONG")

    def command_session(self,automatic=False):
        from uuid import uuid4
        from modules.M2_tradingagents.analysis.market import studies
        from modules.M3_decision_engine.session import trading,execution
        bars=studies(candles()[:-1])
        for module in (trading,execution):
            self.enterContext(patch.object(module,"now_ist",return_value=NOW))
        self.enterContext(patch.object(trading,"is_nse_cash_session_open",return_value=True))
        self.enterContext(patch.object(trading.discovery_service,"load",return_value={"AAA":bars}))
        self.enterContext(patch.object(trading.analysis_service,"signal",return_value={"side":"BUY","reason":"Fixture entry"}))
        if automatic:
            with self.s.store.paper.transaction() as db:
                wallet=db.wallet("NSE")
                wallet["requireApproval"]=False
                db.save_wallet("NSE",wallet)
        def command(action,**kwargs):
            response=self.c.post("/api/v1/command",json=dict(action=action,key=str(uuid4()),**kwargs))
            self.assertEqual(response.status_code,200,response.text)
            return response.json()
        command("Start",config=dict(watchlist=["AAA"],execution="Automatic" if automatic else "Manual",
                                    requireApproval=not automatic,minScore=0))
        return command

    def test_research_to_manual_fill_guardian_and_journey(self):
        from modules.M4_execution import paper_fill
        from models import trading as t
        scan=self.scan(unusual=True,forward=1)
        self.assertEqual(scan["rows"][0]["analysis"]["recommendation"],"CONSIDER_LONG")
        command=self.command_session()
        def advance():
            return self.c.post("/api/v1/command/advance").json()
        state=advance()
        buy=state["pending"]
        self.assertLessEqual(buy["quantity"]*float(buy["limit"]),25000)
        self.assertLessEqual(float(buy["risk"]),500)
        with patch.object(paper_fill,"command_fill",wraps=paper_fill.command_fill) as fill:
            pos=command("Approve",approval=buy["approval"],session_id=state["id"])["position"]
            fill.assert_called_once()
        self.assertEqual(pos["purchase_reason"],"Fixture entry")
        self.assertEqual(pos["assessment"]["correlation_id"],scan["scan"]["id"])
        self.assertTrue(pos["assessment"]["invalidation_conditions"])
        command("Emergency",session_id=state["id"])
        sale=advance()["pending"]
        self.assertEqual(sale["side"],"SELL")
        final=command("Approve",approval=sale["approval"],session_id=state["id"])
        self.assertIsNone(final["position"])
        self.assertGreater(float(final["stats"]["fees"]),0)
        with self.s.store.paper.transaction() as db:
            events=t.research_events
            records=db.conn.execute(db.query(events,events.c.details).where(
                events.c.position_ref==scan["scan"]["id"])).scalars().all()
        self.assertTrue({"M1","M2","M3","M4","M5"}<={r.get("module") for r in records})

    def test_new_rejection_blocks_already_pending_entry(self):
        from modules.M1_stock_selection.scanner.analysis import brief
        from modules.M2_tradingagents.analysis.assessment import analyze_batch
        data=self.scan(unusual=True,forward=1)
        command=self.command_session()
        pending=self.c.post("/api/v1/command/advance").json()
        request=brief(data["rows"][0],NOW)
        request.discovery.technical_indicators["trend"]=-1
        result=analyze_batch(self.s.store,self.s.market,[request],{},lambda:NOW+timedelta(seconds=1))
        self.assertEqual(result["AAA"][1]["recommendation"],"REJECT")
        state=command("Approve",session_id=pending["id"],approval=pending["pending"]["approval"])
        self.assertIsNone(state["position"])
        self.assertEqual(state["stats"]["bought"],0)
        self.assertEqual(state["message"],"M2 REJECT")

    def test_scheduled_automatic_paper_handoff(self):
        from modules.M1_stock_selection.discovery import start_due_profile
        self.s.store.profiles("test",Profile(unusual=True,forward=1,scheduleAt="10:15"))
        start_due_profile(self.s,NOW)
        self.s.thread.join(15)
        self.assertEqual(self.s.current["forwarded"],1)
        self.command_session(automatic=True)
        state=self.c.post("/api/v1/command/advance").json()
        self.assertEqual(state["position"]["assessment"]["correlation_id"],self.s.current["id"])
        self.assertEqual(state["stats"]["bought"],1)

    def test_non_actionable_m2_cannot_buy(self):
        from modules.M1_stock_selection.scanner.analysis import brief
        from modules.M2_tradingagents.analysis.assessment import analyze_batch
        from modules.M4_execution import paper_fill
        command=self.command_session(automatic=True)
        data=self.scan(unusual=True)
        request=brief(data["rows"][0],NOW)
        with patch.object(paper_fill,"command_fill") as fill:
            for expected,trend,eps in (("WATCH",1,-1),("REJECT",-1,5)):
                from uuid import uuid4
                request.analysis_id=uuid4()
                request.discovery.technical_indicators["trend"]=trend
                request.discovery.market_snapshot["eps"]=eps
                report=analyze_batch(self.s.store,self.s.market,[request],{},lambda:NOW+timedelta(seconds=int(trend<0)))["AAA"][1]
                self.assertEqual(report["recommendation"],expected)
                state=self.c.post("/api/v1/command/advance").json()
                self.assertEqual(state["latest"][0]["decision"],"BLOCK")
                self.assertEqual(state["latest"][0]["reason"],"M2 "+expected)
                self.assertIsNone(state["position"])
                command("Stop",session_id=state["id"])
                if expected=="WATCH":
                    command("Start",config=dict(watchlist=["AAA"],execution="Automatic",requireApproval=False,minScore=0))
            fill.assert_not_called()

    def test_desk_routes_with_mock_credentials(self):
        with patch("controllers.broker_controller.bootstrap_broker",return_value=dict(client="12345",token="fixture-token")), \
             patch("controllers.broker_controller.broker_service.connect") as link:
            self.assertEqual(self.c.post("/api/v1/broker/environment").status_code,200)
            link.assert_called_once()
        self.assertEqual(self.c.post("/api/v1/monitor/refresh").status_code,200)
        result=self.c.post("/api/v1/command/backtest",json={})
        self.assertEqual(result.status_code,200,result.text)
        self.assertTrue(result.json()["trades"])

    def test_indicators(self):
        r,bars=describe(candles(),5,NOW)
        self.assertEqual(r["timestamp"],NOW.isoformat())
        self.assertEqual(r["relativeVolume"],2)
        self.assertEqual(r["volume"],240000)
        self.assertEqual(r["comparableDays"],4)
        self.assertEqual(r["previousClose"],200)
        self.assertEqual(bars[-1]["time"]+300,int(NOW.timestamp()))
        self.assertIsNotNone(r["ema200"])
        bad=candles()
        del bad[-5]
        with self.assertRaises(ValueError):
            describe(bad,5,NOW)

    def test_stale_and_holiday(self):
        r,_=describe(candles(),5,NOW+timedelta(days=3))
        self.assertEqual(r["freshness"],"Stale")
        r.update(symbol="AAA",sector=None)
        self.assertFalse(rank([r],Profile(mode="MANUAL",symbols=["AAA"]),{})[0]["selected"])

    def test_search_profiles(self):
        self.assertEqual(len(self.c.get("/api/v1/stocks/search?q=Alpha").json()["rows"]),3)
        cfg = dict(name="Volume",config=dict(unusual=True,momentum=False))
        self.assertIn("Volume",self.c.post("/api/v1/scanner/profiles",json=cfg).json()["profiles"])
        self.assertEqual(self.c.post("/api/v1/scanner/run",json={"weights":{}}).status_code,422)
        self.assertEqual(len(parse_index(b"Company Name,Symbol,Industry\nAlpha,AAA,Tech",1)),1)

    def test_mixed_series_constituents(self):
        raw=b"Company Name,Industry,Symbol,Series\nA,Tech,AAA,EQ\nB,Other,BBB,RR\nC,Other,CCC,BE"
        self.assertEqual(list(parse_index(raw,3)),["AAA"])
        with self.assertRaises(ValueError):
            parse_index(raw,4)
        with self.assertRaises(ValueError):
            parse_index(raw.replace(b"BBB",b"AAA"),3)

    def test_volume_and_no_matches(self):
        data=self.scan(momentum=False,unusual=True,limit=2)
        self.assertEqual(data["scan"]["selected"],2)
        self.assertEqual(data["rows"][0]["symbol"],"AAA")
        self.assertAlmostEqual(data["rows"][0]["score"],sum(data["rows"][0]["breakdown"].values()))
        self.assertEqual(self.scan(minVolume=4)["scan"]["status"],"NO_MATCHES")
        self.assertEqual(self.s.providers["Yahoo"].calls,1)

    def test_forward(self):
        data=self.scan(mode="MANUAL",symbols=["AAA"])
        self.assertTrue(data["rows"][0]["selected"])
        key=data["scan"]["id"]
        def submit():
            return self.c.post("/api/v1/scanner/forward-to-analysis",json=dict(id=key,symbols=["AAA"])).json()["rows"][0]
        r=submit()
        self.assertEqual(r["module2"],"Completed")
        self.assertEqual(r["analysis"]["id"],submit()["analysis"]["id"])
        self.assertEqual(r["analysis"]["provider"],"LOCAL_TECHNICAL")
        from models import trading as t
        from sqlalchemy import func
        with self.s.store.paper.transaction() as db:
            self.assertEqual(db.conn.scalar(db.query(t.analyses,func.count()).select_from(t.analyses)),1)
            self.assertEqual(db.conn.scalar(db.query(t.events,func.count()).select_from(t.events)),0)

    def test_expired_chart_keeps_metrics(self):
        data=self.scan(mode="MANUAL",symbols=["AAA"])
        key=data["scan"]["id"]
        self.assertTrue(self.s.store.detail(key,"AAA")["bars"])
        self.s.store.charts.clear()
        detail=self.s.store.detail(key,"AAA")
        self.assertTrue(detail["expired"])
        self.assertEqual(detail["row"]["symbol"],"AAA")
        self.assertFalse(detail["bars"])

    def test_hybrid_auto(self):
        data=self.scan(mode="HYBRID",symbols=["XYZ","XYZ"],forward=1,momentum=False,unusual=True)
        self.assertEqual(len(data["rows"]),4)
        self.assertEqual(data["scan"]["forwarded"],1)

    def test_stop(self):
        self.fake.ready.clear()
        key=self.c.post("/api/v1/scanner/run",json={}).json()["id"]
        self.assertEqual(self.c.post("/api/v1/scanner/run",json={}).status_code,409)
        self.c.post(f"/api/v1/scanner/{key}/stop",json={})
        self.fake.ready.set()
        self.s.thread.join(3)
        self.assertEqual(self.s.current["status"],"STOPPED")

    def test_failure(self):
        data=self.scan(mode="MANUAL",symbols=["BAD"])
        self.assertEqual(data["scan"]["status"],"FAILED")
        self.assertEqual(data["scan"]["retries"],0)
        self.assertNotIn("price",data["rows"][0])

    def test_trend_and_breakout_screens(self):
        r,_=describe(candles(),5,NOW)
        r.update(symbol="AAA",sector=None,ema50=201,ema200=200,breakout=False)
        profile=Profile(momentum=False,longTrend=True,breakout=True)
        self.assertEqual(rank([r],profile,{})[0]["scanners"],["EMA 50 > 200"])
        r["ema200"]=None
        self.assertFalse(rank([r],profile,{})[0]["selected"])
        r["breakout"]=True
        self.assertEqual(rank([r],profile,{})[0]["scanners"],["Breakout"])
        r["relativeVolume"]=profile.minVolume
        self.assertFalse(rank([r],profile,{})[0]["selected"])

    def test_momentum_gates_and_weights(self):
        r,_=describe(candles(),5,NOW)
        r.update(symbol="AAA",sector=None,rsi=60)
        chosen=rank([r],Profile(),{})[0]
        self.assertEqual(chosen["scanners"],["Momentum"])
        self.assertTrue(chosen["selected"])
        self.assertEqual(chosen["breakdown"]["sector"],0)
        self.assertEqual(chosen["breakdown"]["relative"],0)
        self.assertTrue(0<=chosen["score"]<=100)
        self.assertFalse(rank([r],Profile(minScore=100),{})[0]["selected"])
        r["rsi"]=71
        self.assertFalse(rank([r],Profile(),{})[0]["selected"])

    def test_batch_forward_and_history(self):
        data=self.scan(mode="MANUAL",symbols=["AAA","BBB"])
        key=data["scan"]["id"]
        response=self.c.post("/api/v1/scanner/forward-to-analysis",json=dict(id=key,symbols=["AAA","BBB","AAA"]))
        self.assertEqual(response.json()["forwarded"],2)
        self.assertEqual(self.c.get("/api/v1/scanner/history").json()["rows"][0]["forwarded"],2)
        detail=self.c.get(f"/api/v1/scanner/{key}/results/AAA").json()
        self.assertIn("analysis",detail["row"])
        self.assertEqual(detail["bars"][-1]["close"],detail["row"]["price"])

    def test_closed_session_skips_auto(self):
        with patch("modules.M1_stock_selection.scanner.service.now_ist",return_value=NOW+timedelta(days=1)):
            values=candles()[:-1]
            for i in range(12,75):
                values.append(dict(values[-1],time=values[-1]["time"]+300))
            self.fake.fetch=lambda names,minutes:{s:values for s in names}
            data=self.scan(unusual=True,forward=2)
            self.assertGreater(data["scan"]["selected"],0)
            self.assertEqual(data["scan"]["forwarded"],0)
            self.assertEqual(data["rows"][0]["freshness"],"Prior close")
