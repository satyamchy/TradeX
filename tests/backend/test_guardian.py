"""Isolated M5 tests. No network, real portfolio, or model credentials required."""
from datetime import timedelta
from decimal import Decimal as D
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock,patch
from uuid import uuid4

from test_auth import authenticated, fixture_wallet
from main import app
from modules.M4_execution.gateways.desk_broker import DhanBroker
from modules.M5_position_monitoring.approvals import sale_terms, validate_sale
from utils.nse_session import now_ist
from models import guardian as store
from modules.M5_position_monitoring.guardian import evidence as tools
from config.guardian import Config
from schemas.guardian_schema import Command
from modules.M5_position_monitoring.guardian.service import GuardianService


def books(mark=110,qty=10):
    now = now_ist().isoformat()
    stock = dict(tradingSymbol="TEST",securityId="123",exchange="NSE",quoteSegment="NSE_EQ",
                 avgCostPrice=100,availableQty=qty,totalQty=qty,ltp=mark,lastTrade=now,quotedAt=now)
    return dict(status="Connected",Holdings=[stock],Positions=[],Orders=[],Trades=[])


class GuardianTests(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.path = Path(folder)/"paper.db"
        self.enterContext(patch.dict("os.environ",DHAN_ACCESS_TOKEN="",TRADEX_LEDGER=str(self.path),
            GUARDIAN_OLLAMA_MODEL="",GUARDIAN_FIXED_INR="0",GUARDIAN_TAX_BPS="10",
            GUARDIAN_BROKERAGE_BPS="3",GUARDIAN_CHARGES_BPS="2",GUARDIAN_HISTORY_DB=""))
        self.enterContext(patch.object(tools,"is_nse_cash_session_open",return_value=True))
        self.paper = fixture_wallet(self.path)
        self.market = Mock()
        self.market.load.side_effect = ConnectionError()
        self.service = GuardianService(self.paper,self.market,"test")
        self.service.sync(books())

    def row(self):
        return self.service.view()[0]

    def send(self,action,**data):
        row = self.row()
        return self.service.command(Command(action=action,key=uuid4(),position=row["id"],
                                            version=row["version"],**data))

    def test_net_gate(self):
        self.assertEqual(sale_terms("100",1,"100.05")["breakEven"],"100.35")
        with self.assertRaises(PermissionError):
            validate_sale("100",1,1,D("100.05"),D(110))
        with self.assertRaises(ValueError):
            validate_sale("100",1,2,D("101"),D(110))
        with self.assertRaises(ValueError):
            validate_sale("100",1,1,D("105.01"),D(110))

    def test_manual_approval_and_replay(self):
        self.send("sell",quantity=2,limit="100.10")
        req=self.row()["approval"]
        self.assertEqual(self.row()["sold"],0)
        with self.assertRaises(ValueError):
            self.send("approve",approval=uuid4())
        self.send("approve",approval=req["id"])
        self.assertEqual(self.row()["available"],8)
        with self.assertRaises(ValueError):
            self.send("approve",approval=req["id"])
        self.assertEqual(self.row()["sold"],2)
        self.assertEqual(store.history(self.paper,self.row()["id"])[0]["pnl"],req["net"])

    def test_equal_clock_approval_order(self):
        from datetime import datetime, timezone
        with patch("models.ledger.datetime") as clock:
            clock.now.return_value=datetime.now(timezone.utc)
            self.send("sell",quantity=2,limit="100.10")
            self.send("approve",approval=self.row()["approval"]["id"])
        actions=[row["action"] for row in store.history(self.paper,self.row()["id"])]
        self.assertEqual(actions[:3],["Paper LIMIT filled","Paper LIMIT requested","Loss approved"])

    def test_cutoff_rejection(self):
        self.service.sync(books(95))
        self.send("save",rules=dict(cutoff=97,auto=True,reason="Original thesis"))
        self.service.monitor()
        req=self.row()["approval"]
        self.assertLess(D(req["net"]),0)
        self.send("reject",approval=req["id"])
        self.service.monitor()
        self.assertFalse(self.row()["settings"]["auto"])
        self.assertIsNone(self.row()["approval"])
        self.assertEqual(self.row()["available"],10)

    def test_slippage_blocks_approval(self):
        self.send("sell",quantity=2,limit=96)
        req=self.row()["approval"]
        self.service.sync(books(92))
        with self.assertRaises(ValueError):
            self.send("approve",approval=req["id"])
        self.assertEqual(self.row()["sold"],0)

    def test_expiry(self):
        self.send("sell",quantity=1,limit=90)
        request=self.row()["approval"]
        self.service.config=Config(approval_seconds=-1)
        with self.assertRaises(ValueError):
            self.send("approve",approval=request["id"])

    def test_trailing_and_partial_restart(self):
        self.send("save",rules=dict(trail=2,quantity=3,auto=True))
        self.service.monitor()
        self.service.sync(books(120))
        self.service.monitor()
        self.service=GuardianService(self.paper,self.market,"test")
        self.service.sync(books(117))
        self.service.monitor()
        self.service.monitor()
        self.assertEqual(self.row()["available"],7)
        self.assertEqual(self.row()["quantity"],10)
        self.assertFalse(self.row()["settings"]["auto"])

    def test_profit_percentage(self):
        self.send("save",rules=dict(percent=5,auto=True,quantity=2))
        self.service.monitor()
        self.assertEqual(self.row()["sold"],2)
        self.assertIn("105",self.row()["status"])

    def test_blocked_and_partial_broker_fills(self):
        self.send("sell",quantity=10,limit=80)
        data=books(110,7)
        data["Orders"]=[dict(transactionType="SELL",securityId="123",quantity=6,filledQty=3,
                             orderStatus="PART_TRADED")]
        self.service.sync(data)
        self.assertIsNone(self.row()["approval"])
        with self.assertRaises(ValueError):
            self.send("sell",quantity=1,limit=105)
        data["Orders"][0]["orderStatus"]="TRADED"
        self.service.sync(data)
        with self.assertRaises(ValueError):
            self.send("sell",quantity=8,limit=105)
        self.assertEqual(self.row()["sold"],0)

    def test_stale_and_unknown_order_book(self):
        for data in [books() | {"Orders":None},books()]:
            if data["Orders"] is not None:
                data["Holdings"][0]["lastTrade"]=(now_ist()-timedelta(minutes=15)).isoformat()
            self.service.sync(data)
            with self.assertRaises(ValueError):
                self.send("sell",quantity=1,limit=105)

    def test_ai_schedule_cache_and_no_authority(self):
        self.send("save",rules=dict(interval=5,reason="Test reason"))
        self.service.agent.config=Config(model="mock")
        answer=dict(recommendation="EXIT_RECOMMENDED",sellPrice=90,cutoff=87,confidence=.7,
                    reasoning="Example",risk="Loss")
        with patch("httpx.post") as call:
            call.return_value.json.return_value={"message":{"content":json.dumps(answer)}}
            self.service.analyse(scheduled=True)
            self.service.analyse(scheduled=True)
            self.send("analyse")
            self.assertEqual(call.call_count,1)
            self.assertIn("Test reason",str(call.call_args))
        self.assertEqual(self.row()["analysis"]["source"],"mock")
        self.assertEqual(self.row()["sold"],0)
        self.assertIsNone(self.row()["approval"])

    def test_invalid_ai(self):
        self.service.agent.config=Config(model="mock")
        with patch("httpx.post") as call:
            call.return_value.json.return_value={"message":{"content":'{"action":"order"}'}}
            self.send("all")
        self.assertEqual(self.row()["analysis"]["source"],"Technical rules")
        self.assertTrue(self.row()["analysis"]["warning"])

    def test_dhan_reads_only(self):
        broker=DhanBroker()
        broker.sdk=Mock()
        def ok(data):
            return dict(status="success",data=data)
        broker.sdk.get_fund_limits.return_value=ok({"availableBalance":100})
        broker.sdk.get_holdings.return_value=ok(books()["Holdings"])
        for name in ("get_order_list","get_positions","get_trade_book"):
            getattr(broker.sdk,name).return_value=ok([])
        broker.sdk.quote_data.return_value=ok({"data":{"NSE_EQ":{"123":{"last_price":112,
            "last_trade_time":now_ist().isoformat()}}}})
        broker.sdk.get_trade_history.return_value=ok([dict(transactionType="BUY",securityId="123",
            tradingSymbol="TEST",productType="CNC",exchangeSegment="NSE_EQ",exchangeTime="2026-12-15 10:30:00")])
        self.service.sync(broker.account())
        self.assertEqual(self.row()["price"],"112")
        self.assertEqual(self.row()["purchased"],"2026-12-15 10:30:00")
        broker.sdk.place_order.assert_not_called()

    def test_rest_and_wallet(self):
        with authenticated(app,headers={"X-TradeX":"local"}) as c:
            c.post("/api/v1/paper",json=dict(wallet="DEMO",action="BUY",quantity=5,key=str(uuid4())))
            url="/api/v1/guardian"
            item=c.get(url).json()["rows"][0]
            body=dict(action="sell",position=item["id"],quantity=2,limit=90,key=str(uuid4()))
            self.assertEqual(c.post(url,json=body).status_code,200)
            self.assertIn("Duplicate",c.post(url,json=body).json()["message"])
            current=c.get(url).json()["rows"][0]
            self.assertEqual(current["quantity"],5)
            response=c.post(url,json=dict(position=item["id"],action="approve",key=str(uuid4()),
                                         version=current["version"],approval=current["approval"]["id"]))
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(c.get(url).json()["rows"][0]["quantity"],3)
            self.assertEqual(c.get(url+"/history",params={"position":item["id"]}).json()["rows"][0]["quantity"],2)

    def test_legacy_manual_and_emergency_gate(self):
        from schemas.trading_schema import Command as DeskCommand
        from modules.M2_tradingagents.analysis.market import studies,aggregate,sample
        from schemas.market_schema import Query
        from datetime import date
        bars=studies(aggregate(sample(date(2026,1,5),date(2026,1,6)),5,2e9))
        def submit(action):
            return self.paper.process("DEMO",Query(symbol="DEMO"),bars,
                DeskCommand(key=uuid4(),wallet="DEMO",action=action))
        submit("BUY")
        self.assertIn("Loss approval",submit("Emergency"))
        demo=next(r for r in self.service.view() if r.get("wallet")=="DEMO")
        self.assertTrue(demo["approval"])
        self.service.command(Command(action="reject",position=demo["id"],key=uuid4(),
                                      approval=demo["approval"]["id"]))
        self.assertTrue(self.paper.snapshot("DEMO")["position"])
        self.assertEqual(self.paper.snapshot("DEMO")["mode"],"Paused")

    def test_pending_guardian_prevents_trading_page_override(self):
        from schemas.trading_schema import Command as DeskCommand
        from schemas.market_schema import Query
        from modules.M2_tradingagents.analysis.market import studies,aggregate,sample
        from datetime import date
        bars=studies(aggregate(sample(date(2026,1,5),date(2026,1,6)),5,2e9))
        def submit(action):
            return self.paper.process("DEMO",Query(symbol="DEMO"),bars,
                DeskCommand(key=uuid4(),wallet="DEMO",action=action))
        submit("BUY")
        demo=next(r for r in self.service.view() if r.get("wallet")=="DEMO")
        self.service.command(Command(action="sell",position=demo["id"],key=uuid4(),quantity=1,limit=90))
        self.assertIn("approval",submit("exit"))
        self.assertTrue(self.paper.snapshot("DEMO")["position"])
        self.assertNotIn("lossRequest",self.paper.snapshot("DEMO")["position"])

    def test_realized_ledger_and_version(self):
        self.send("sell",quantity=2,limit=105)
        with self.assertRaises(ValueError):
            self.service.command(Command(key=uuid4(),position=self.row()["id"],action="sell",
                                         version=0,quantity=2,limit=105))
        self.assertEqual(self.row()["available"],8)

    def test_marketable_target_and_closed_history(self):
        self.send("save",rules=dict(target="108.50",auto=True))
        self.service.monitor()
        self.assertEqual(self.row()["available"],0)
        self.assertEqual(store.recent(self.paper,"test")[0]["limit"],"108.50")
        self.assertEqual(store.recent(self.paper,"different"),[])
        self.assertGreater(D(store.recent(self.paper,"test")[0]["pnl"]),0)

    def test_broker_reconciliation_records_fills_once(self):
        data=books(qty=8)
        data["Orders"]=[dict(orderId="example",transactionType="SELL",securityId="123",
            orderStatus="PART_TRADED",filledQty=2,quantity=5,averageTradedPrice=111)]
        self.service.sync(data)
        self.service.sync(data)
        self.assertEqual(len(store.recent(self.paper,"test")),1)
        data["Orders"][0]=dict(data["Orders"][0],orderStatus="TRADED",filledQty=5)
        data["Holdings"][0].update(totalQty=5,availableQty=5)
        self.service.sync(data)
        self.assertEqual(self.row()["available"],5)
        self.assertEqual(store.recent(self.paper,"test")[0]["filled"],5)

    def test_no_sale_when_no_fresh_fill_possible(self):
        self.send("save",rules=dict(target=105,auto=True))
        self.service.sync({})
        self.service.monitor()
        self.assertEqual(self.service.view(),[])
        self.assertFalse(store.recent(self.paper,"test"))
