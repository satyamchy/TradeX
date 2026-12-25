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
from schemas.discovery_schema import Profile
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
