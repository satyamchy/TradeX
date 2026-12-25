import unittest
from unittest.mock import patch, Mock
from test_auth import authenticated, fixture_wallet
from main import app
from modules.M4_execution.gateways.desk_broker import DhanBroker


class BrokerTests(unittest.TestCase):
    def test_auth(self):
        b = DhanBroker()
        b.sdk = Mock()
        b.sdk.get_fund_limits.return_value = dict(status="failure", remarks="invalid token secret")
        status = b.account()["status"]
        self.assertIn("Authentication", status)
        self.assertNotIn("secret", status)

    def test_denied_book_identifies_the_read_without_exposing_credentials(self):
        broker = DhanBroker()
        broker.sdk = Mock()
        broker.sdk.get_fund_limits.return_value = dict(status="success", data={})
        broker.sdk.get_order_list.return_value = dict(status="failure", remarks="403 forbidden secret")
        result = broker.account()
        self.assertIn("denied for Orders", result["status"])
        self.assertNotIn("secret", str(result))
        self.assertNotIn("synced", result)
        broker.sdk.place_order.assert_not_called()

    def test_books(self):
        b = DhanBroker()
        b.sdk = Mock()
        b.sdk.get_fund_limits.return_value = dict(status="success", data={"availabelBalance": 120})
        for name in ("get_order_list", "get_holdings", "get_trade_book"):
            getattr(b.sdk,name).return_value = dict(status="success", data=[])
        b.sdk.get_positions.return_value = dict(status="success", data=[{"netQty": 2, "token":"secret"}])
        result = b.account()
        self.assertEqual(result["available"], 120)
        self.assertEqual(result["Positions"][0]["netQty"], 2)
        self.assertNotIn("secret", str(result))
        b.sdk.place_order.assert_not_called()

    @patch.dict("os.environ", DHAN_ACCESS_TOKEN="")
    def test_start(self):
        with TemporaryDirectory() as folder, patch.dict("os.environ", TRADEX_LEDGER=str(Path(folder)/"wallet.db")), authenticated(app) as c:
            self.assertEqual(c.get("/api/v1/snapshot").status_code, 200)
            self.assertEqual(c.get("/").status_code, 200)
            for _ in range(2):
                with c.websocket_connect("/api/v1/events", headers={"origin":"http://testserver"}) as ws:
                    self.assertIn("account", ws.receive_json())

from modules.M2_tradingagents.analysis.market import aggregate, studies, sample
from datetime import date


class MarketTests(unittest.TestCase):
    def test_bars(self):
        data = sample(date(2026,12,17), date(2026,12,18))
        for m in [1,5,15,30]:
            bars = studies(aggregate(data,m,2e9))
            self.assertEqual(len(bars),375//m)
            self.assertIn("fast",bars[-1])
        self.assertFalse(aggregate(data,5,data["timestamp"][4]))
        for values in data.values():
            values.pop(2)
        self.assertEqual(len(aggregate(data,5,2e9)),74)

    @patch.dict("os.environ", DHAN_ACCESS_TOKEN="")
    def test_market_offline(self):
        with TemporaryDirectory() as folder, patch.dict("os.environ", TRADEX_LEDGER=str(Path(folder)/"wallet.db")), authenticated(app) as c:
            self.assertEqual(c.post("/api/v1/market",json={"symbol":"TCS","source":"DHAN"}).status_code,403)
            self.assertEqual(c.post("/api/v1/market",json={"symbol":"DEMO"}).json()["source"],"Synthetic replay")

from schemas.trading_schema import Study
from modules.M2_tradingagents.analysis.strategy import backtest, evaluate
from decimal import Decimal


class StrategyTests(unittest.TestCase):
    def test_replay(self):
        data = sample(date(2026,12,17), date(2026,12,18))
        bars = studies(aggregate(data,5,2e9))
        q = Study(symbol="DEMO",cost="0.75")
        result = evaluate(q,dict(bars=bars,source="test"))
        self.assertEqual({r["side"] for r in result["history"]},{"BUY","SELL"})
        run = backtest(q,dict(bars=bars,source="test"))
        self.assertTrue(run["trades"])
        self.assertEqual(Decimal(run["costs"]),len(run["trades"])*q.cost)
        self.assertEqual(sum(Decimal(t["pnl"]) for t in run["trades"]),Decimal(run["net"]))

from schemas.trading_schema import Command
from schemas.market_schema import Query
from modules.M3_decision_engine.session.paper import initial
from modules.M3_decision_engine.session.entry import check
from tempfile import TemporaryDirectory
from pathlib import Path
from uuid import uuid4


class PaperTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"test.db"
        self.wallet=fixture_wallet(self.path)
        self.q=Query(symbol="DEMO")
        self.bars=studies(aggregate(sample(date(2026,1,5),date(2026,1,9)),5,2e9))

    def send(self,action):
        cmd=Command(wallet="DEMO",action=action,key=uuid4()) if action else None
        return self.wallet.process("DEMO",self.q,self.bars,cmd)

    def test_limits(self):
        state=initial("X")
        self.assertIn("margin",check(state,"BUY",Decimal(100),Decimal(99),Decimal(102),1200,True))
        self.assertIn("Invalid",check(state,"BUY",Decimal(100),Decimal(101),Decimal(102),1,True))
        self.assertIn("stale",check(state,"BUY",Decimal(100),Decimal(99),Decimal(102),1,False))

    def test_pause_restart(self):
        cmd=Command(wallet="DEMO",action="BUY",key=uuid4())
        self.assertIn("FILLED",self.wallet.process("DEMO",self.q,self.bars,cmd))
        self.assertIn("Duplicate",self.wallet.process("DEMO",self.q,self.bars,cmd))
        self.assertIn("REJECTED",self.send("BUY"))
        self.send("Paused")
        self.wallet=fixture_wallet(self.path)
        self.assertTrue(self.wallet.snapshot("DEMO")["position"])
        for _ in range(60):
            self.send(None)
        self.assertIsNone(self.wallet.snapshot("DEMO")["position"])
        self.assertNotEqual(self.wallet.snapshot("DEMO")["cash"],"100000")

    def test_entry_approval(self):
        self.send("Running")
        for _ in range(350):
            self.send(None)
            pending=self.wallet.snapshot("DEMO").get("pendingEntry")
            if pending:
                break
        self.assertTrue(pending)
        self.assertIsNone(self.wallet.snapshot("DEMO")["position"])
        self.wallet=fixture_wallet(self.path)
        cmd=Command(wallet="DEMO",action="approve_entry",approval=pending["id"],key=uuid4())
        self.assertIn("FILLED",self.wallet.process("DEMO",self.q,self.bars,cmd))
        self.assertIn("Duplicate",self.wallet.process("DEMO",self.q,self.bars,cmd))

    def test_auto(self):
        self.wallet.process("DEMO",self.q,self.bars,Command(wallet="DEMO",action="policy",key=uuid4(),requireApproval=False))
        self.send("Running")
        for _ in range(90):
            self.send(None)
        s=self.wallet.snapshot("DEMO")
        closed=[Decimal(e["pnl"]) for e in s["events"] if "pnl" in e]
        self.assertTrue(closed)
        self.assertEqual(sum(closed)+100000,Decimal(s["cash"]))

    def test_emergency(self):
        self.send("SELL")
        self.send("Emergency")
        s=self.wallet.snapshot("DEMO")
        self.assertIsNone(s["position"])
        self.assertEqual(Decimal(s["stats"]["pnl"]),0)
        self.assertIn("REJECTED",self.send("BUY"))

    def test_performance(self):
        from modules.M6_activity.analytics import performance
        result=performance([dict(strategy="EMA",pnl=str(x)) for x in [10,-3,-6,5]])
        self.assertEqual(result["winRate"],"50.0%")
        self.assertEqual(result["drawdown"],"9")
        self.assertEqual(result["pnl"],"6")

    def test_worker(self):
        from config.worker import single_worker
        with single_worker(self.path):
            with self.assertRaises(RuntimeError), single_worker(self.path):
                pass
        with single_worker(self.path):
            pass

    def test_disconnect(self):
        self.send("BUY")
        q=Command(wallet="DEMO",action="Emergency",key=uuid4())
        self.wallet.process("DEMO",self.q,[],q)
        state=self.wallet.snapshot("DEMO")
        self.assertTrue(state["position"])
        self.assertEqual(state["mode"],"Emergency")
        self.send(None)
        self.assertIsNone(self.wallet.snapshot("DEMO")["position"])

    def test_rest(self):
        with patch.dict("os.environ",TRADEX_LEDGER=str(self.path),DHAN_ACCESS_TOKEN=""), authenticated(app) as c:
            body=dict(wallet="DEMO",action="BUY",key=str(uuid4()))
            self.assertEqual(c.post("/api/v1/paper",json=body,headers={"X-TradeX":""}).status_code,403)
            response=c.post("/api/v1/paper",json=body,headers={"X-TradeX":"local"})
            self.assertIn("FILLED",response.json()["message"])
            for name in ("signals","backtest"):
                self.assertEqual(c.post("/api/v1/"+name,json={"symbol":"DEMO"}).status_code,200)
            self.assertEqual(c.get("/docs").status_code,404)
            self.assertEqual(c.get("/openapi.json").status_code,404)


    def test_rules(self):
        from modules.M2_tradingagents.analysis.rules import RULES
        for key in RULES:
            q=Study(symbol="DEMO",strategy=key)
            data=dict(source="test",bars=self.bars)
            result=evaluate(q,data)
            self.assertIn(key,result["latest"]["strategy"])
            self.assertIn("net",backtest(q,data))
        self.assertEqual(len(RULES),10)

    def test_quote_batch(self):
        b=DhanBroker()
        b.sdk=Mock()
        b.master={("NSE","XYZ"):{"1"},("NSE","ABC"):{"2"}}
        b.expires=float("inf")
        b.sdk.quote_data.return_value=dict(status="success",data={"data":{"NSE_EQ":{"1":{"last_price":12}}}})
        rows=b.quotes(["XYZ","ABC"])
        self.assertEqual(rows[0]["ltp"],12)
        self.assertIsNone(rows[1]["ltp"])
        b.sdk.quote_data.assert_called_once_with({"NSE_EQ":[1,2]})

    def test_scan_health_and_audit(self):
        with patch.dict("os.environ",TRADEX_LEDGER=str(self.path),DHAN_ACCESS_TOKEN=""), authenticated(app) as c:
            self.assertTrue(c.get("/api/v1/health").json()["ready"])
            response=c.post("/api/v1/scan",json={"symbols":["DEMO","XYZ"],"source":"DHAN"})
            rows=response.json()["rows"]
            self.assertEqual(rows[0]["symbol"],"DEMO")
            self.assertEqual(rows[1]["side"],"Unavailable")
            self.assertEqual(c.get("/api/v1/activity").json()["rows"][0]["action"],"scan")

    def test_pending_manual_exit(self):
        self.send("SELL")
        cmd=Command(wallet="DEMO",action="exit",key=uuid4())
        self.wallet.process("DEMO",self.q,[],cmd)
        self.assertEqual(self.wallet.snapshot("DEMO")["mode"],"Emergency")
        self.assertIn("pending",self.send("Running"))
        self.send(None)
        self.assertFalse(self.wallet.snapshot("DEMO")["position"])
