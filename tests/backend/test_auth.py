import os
import unittest
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import contextmanager
from unittest.mock import patch
from uuid import uuid4
import jwt
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from main import app
from config.settings import hosts, origins
from controllers.auth_controller import attempts
from config.init_db import initialize
from config.settings import cookie
from models.accounts import Session

URL = "/api/v1/"
PASSWORD = "example password 938"
HEADERS = {"origin":"http://testserver","X-TradeX":"local"}


@contextmanager
def authenticated(application, headers=None):
    path = Path(os.environ["TRADEX_LEDGER"]).parent/"auth.sqlite"
    attempts.clear()
    app.middleware_stack = None
    hosts.append("testserver")
    origins.append(HEADERS["origin"])
    try:
        with patch.dict(os.environ, DATABASE_URL="sqlite:///"+path.as_posix(),
                        JWT_SECRET=uuid4().hex, APP_ENV="test", COOKIE_SECURE="false",
                        CREDENTIALS_KEY=Fernet.generate_key().decode(),OWNER_USERNAME="first",
                        OWNER_EMAIL="owner@example.com",OWNER_PASSWORD=PASSWORD), TestClient(application,headers=HEADERS) as c:
            assert c.post(URL+"auth/login",json=dict(login="first",password=PASSWORD)).status_code==200
            yield c
    finally:
        hosts.pop()
        origins.pop()
        app.middleware_stack = None


class AuthTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ,TRADEX_LEDGER=str(Path(folder)/"wallet.db")))
        self.c = self.enterContext(authenticated(app))
        self.owner = self.c.get(URL+"auth/me").json()
        self.original = self.c.cookies[cookie()]

    def test_paper_log_isolation(self):
        from utils.nse_session import now_ist
        body = dict(action="Autopilot", key=str(uuid4()), config=dict(execution="Automatic", watchlist=["INFY"]))
        self.c.post(URL+"command", json=body).raise_for_status()
        path = URL+"command/paper-log?day="+str(now_ist().date())
        rows = self.c.get(path).json()["events"]
        self.assertEqual(rows[0]["stage"], "Enabled")
        self.assertNotIn("authorization", rows[0]["config"])
        self.create("other")
        self.login("other")
        self.assertEqual(self.c.get(path).json()["events"], [])

    def test_timeline_isolation(self):
        body=dict(wallet="DEMO",action="BUY",key=str(uuid4()))
        self.c.post(URL+"paper",json=body).raise_for_status()
        feed=self.c.get(URL+"timeline?symbol=DEMO").json()
        evt=feed["rows"][0]
        self.assertTrue(evt["correlation_id"])
        self.c.post(URL+"receipt",json=dict(id=evt["id"],read=True)).raise_for_status()
        self.assertIn(evt["id"],self.c.get(URL+"timeline").json()["read"])
        self.create("other")
        self.login("other")
        self.assertEqual(self.c.get(URL+"timeline").json()["rows"],[])
        self.assertEqual(self.c.get(URL+"timeline").json()["read"],[])

    def test_discovery_schedule(self):
        from modules.M1_stock_selection.discovery import run_due
        from utils.nse_session import IST
        from datetime import datetime
        desk=app.state.desks.items[self.owner["id"]]
        self.c.post(URL+"scanner/profiles",json=dict(name="Morning",config={})).raise_for_status()
        self.c.post(URL+"schedule",json=dict(enabled=True,profile="Morning",start="09:30",interval=15)).raise_for_status()
        with patch.object(desk.scanner,"start",return_value={"id":"sample"}) as start:
            for minute in (30,30,31,45):
                run_due(desk,datetime(2026,1,5,9,minute,tzinfo=IST))
            self.assertEqual(start.call_count,2)
        self.assertFalse(self.c.get(URL+"notifications").json()["enabled"])
        r=self.c.post(URL+"notifications",json=dict(enabled=False,token="123:secret",chat="123"))
        self.assertNotIn("secret",r.text)
        self.assertTrue(r.json()["configured"])

    def test_research_isolation(self):
        key="private-test-token"
        cfg=dict(provider="Groq",model="test-model",key=key)
        self.assertNotIn(key,self.c.post(URL+"providers",json=cfg).text)
        request=dict(symbol="DEMO",key=str(uuid4()))
        with patch("modules.M2_tradingagents.analysis.research.httpx.post") as send:
            send.return_value.json.return_value={"choices":[{"message":{"content":"Report "+key}}],"usage":{"total_tokens":10}}
            report=self.c.post(URL+"research",json=request)
            self.assertEqual(report.status_code,200,report.text)
            self.assertNotIn(key,report.text)
            self.assertEqual(self.c.post(URL+"research",json=request).status_code,409)
            self.assertEqual(send.call_count,1)
        self.assertNotIn(key,self.c.get(URL+"timeline").text)
        self.assertEqual(self.c.get(URL+"providers").json()["default"],"Groq")
        self.create("trader2")
        self.login("trader2")
        self.assertIsNone(self.c.get(URL+"providers").json()["default"])
        self.assertEqual(self.c.post(URL+"research",json=request).status_code,409)

    def test_compare(self):
        self.c.post(URL+"strategy-settings",json=dict(name="EMA",enabled=False)).raise_for_status()
        result=self.c.post(URL+"compare",json=dict(symbol="DEMO"))
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(len(result.json()["rows"]),9)

    def test_correlated_paper_journey(self):
        trace=uuid4().hex
        q=dict(symbol="DEMO",journey=trace)
        self.c.post(URL+"signals",json=q).raise_for_status()
        self.c.post(URL+"paper",json=dict(wallet="DEMO",action="BUY",journey=trace,key=str(uuid4()))).raise_for_status()
        rows=self.c.get(URL+"timeline?symbol=DEMO&trace="+trace).json()["rows"]
        self.assertTrue({"M2","M3","M4","M5"}.issubset({r["module"] for r in rows}))
        fill=next(e for e in rows if e["action"].startswith("FILLED"))
        linked=self.c.get(URL+"timeline?symbol=DEMO&trace="+fill["position_id"]).json()["rows"]
        self.assertIn(trace,{e["correlation_id"] for e in linked})
        self.assertFalse(self.c.get(URL+"timeline?symbol=DEMO&day=2000-01-01").json()["rows"])

    def test_agent_watchlist_and_outcomes(self):
        self.c.post(URL+"watchlist",json={"symbols":["DEMO"]}).raise_for_status()
        self.c.post(URL+"agents",json={"agent":"comparison","enabled":False}).raise_for_status()
        self.assertEqual(self.c.post(URL+"compare",json={"symbol":"DEMO"}).status_code,409)
        trace=uuid4().hex
        self.c.post(URL+"signals",json=dict(symbol="DEMO",journey=trace)).raise_for_status()
        for action in ("SELL","exit"):
            self.c.post(URL+"paper",json=dict(wallet="DEMO",action=action,journey=trace,key=str(uuid4()))).raise_for_status()
        data=self.c.get(URL+"outcomes").json()
        self.assertEqual(data["linked"],1)
        self.assertIn("Prior signal",{r["group"] for r in data["rows"]})
        self.create("newtrader")
        self.login("newtrader")
        for path in ("agents","watchlist"):
            self.assertEqual(self.c.get(URL+path).json(),{})
        self.assertEqual(self.c.get(URL+"outcomes").json()["exits"],0)

    def test_daily_research_and_delayed_candles(self):
        bars=[dict(time=1740000000+i*86400,open=100+i,close=101+i,high=102+i,low=99+i,volume=1000)
              for i in range(220)]
        with patch("modules.M2_tradingagents.analysis.horizons.daily",return_value=dict(bars=bars,source="Yahoo Finance",fetchedAt="fixture")):
            response=self.c.post(URL+"horizon",json=dict(symbol="TEST",horizon="LONG_TERM"))
            self.assertEqual(response.json()["slow"],200)
        from utils.nse_session import now_ist
        bars[0]["time"]=int(now_ist().replace(hour=9,minute=15,second=0,microsecond=0).timestamp())-86400
        with patch("modules.M2_tradingagents.analysis.history.Yahoo.fetch",return_value={"TEST":[bars[0]]}):
            response=self.c.post(URL+"market",json=dict(symbol="TEST",source="Yahoo",minutes=5))
            self.assertIn("Yahoo",response.json()["source"])

    def test_profile_controls(self):
        values = dict(trading=False, buying=True, selling=False, ai_analysis=False)
        for field in ("selling","ai_analysis","trading"):
            response = self.c.post(URL+"auth/controls",json=dict(field=field,enabled=False))
            response.raise_for_status()
        self.assertEqual(response.json(),values)
        self.assertEqual(self.c.get(URL+"auth/me").json()["controls"],values)
        self.assertEqual(self.c.post(URL+"guardian",json=dict(action="all",key=str(uuid4()))).status_code,409)
        for action in ("BUY","SELL","Running"):
            body = dict(action=action,key=str(uuid4()),wallet="DEMO")
            self.assertEqual(self.c.post(URL+"paper",json=body).status_code,422)
        self.assertEqual(self.c.post(URL+"auth/controls",json={**values,"role":"OWNER"}).status_code,422)

    def create(self,name,role="TRADER",**kw):
        r = self.c.post(URL+"users",json=dict(username=name,email=name+"@example.com",
                         password=PASSWORD,role=role,**kw))
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def login(self,name):
        r = self.c.post(URL+"auth/login",json=dict(login=name,password=PASSWORD))
        self.assertEqual(r.status_code,200)
        self.assertIn("HttpOnly",r.headers["set-cookie"])

    def restore(self):
        self.c.cookies.clear()
        self.c.cookies.set(cookie(),self.original,domain="testserver.local")

    def test_sessions(self):
        initialize(app.state.db)
        self.assertEqual(self.owner,self.c.get(URL+"auth/me").json())
        self.assertEqual(self.c.post(URL+"auth/logout",headers={"origin":"https://untrusted.example"}).status_code,403)
        self.c.post(URL+"auth/logout")
        self.restore()
        self.assertEqual(self.c.get(URL+"snapshot").status_code,401)
        with self.assertRaises(WebSocketDisconnect):
            with self.c.websocket_connect(URL+"events"):
                pass
        self.login("owner@example.com")
        claims = jwt.decode(self.c.cookies[cookie()],os.environ["JWT_SECRET"],algorithms=["HS256"])
        self.assertAlmostEqual(claims["exp"]-time.time(),86400,delta=5)
        with app.state.db.begin() as db:
            db.get(Session,claims["jti"]).expires = 1
        self.assertEqual(self.c.get(URL+"auth/me").status_code,401)
        self.login("first")
        self.assertEqual(self.c.post(URL+"auth/password",json=dict(current=PASSWORD,password=PASSWORD+"!")).status_code,200)
        self.assertEqual(self.c.get(URL+"auth/me").status_code,401)
        for _ in range(7):
            r = self.c.post(URL+"auth/login",json=dict(login="unknown",password="x"))
        self.assertEqual(r.status_code,429)

    def test_isolation(self):
        self.enterContext(patch("modules.M4_execution.gateways.desk_broker.DhanBroker.account",return_value={"status":"Offline"}))
        trader = self.create("second")
        self.create("observe","VIEWER",dashboard_id=self.owner["id"])
        self.create("blocked","VIEWER")
        self.c.post(URL+"paper",json=dict(wallet="DEMO",action="BUY",quantity=5,key=str(uuid4()))).raise_for_status()
        with patch("modules.M4_execution.gateways.desk_broker.DhanBroker.read",return_value={"dhanClientId":"123456"}):
            body = dict(client="123456",token="fake-token-value")
            self.c.post(URL+"broker",json=body).raise_for_status()
            self.login("second")
            self.assertEqual(self.c.post(URL+"broker",json={**body,"token":"second-fake-token"}).status_code,409)
            self.assertEqual(self.c.post(URL+"broker",json={**body,"client":"456789"}).status_code,400)
        with patch("modules.M4_execution.gateways.desk_broker.DhanBroker.read",return_value={"dhanClientId":"456789"}):
            self.assertEqual(self.c.post(URL+"broker",json={**body,"client":"456789"}).status_code,409)
        self.assertEqual(self.c.post(URL+"broker",json={**body,"user_id":self.owner["id"]}).status_code,422)
        self.assertEqual(self.c.get(URL+"users").status_code,403)
        self.assertIsNone(self.c.get(URL+"snapshot?user_id="+self.owner["id"]).json()["wallets"]["DEMO"]["position"])
        self.assertEqual(self.c.get(URL+"activity").json()["rows"],[])
        self.assertEqual(self.c.get(URL+"guardian").json()["rows"],[])
        self.login("observe")
        for name in ["paper","broker","guardian","scanner/run","users","auth/controls"]:
            self.assertEqual(self.c.post(URL+name,json={}).status_code,403)
        with self.c.websocket_connect(URL+"events") as ws:
            self.assertEqual(list(ws.receive_json()),["balances"])
        self.login("blocked")
        self.assertEqual(self.c.get(URL+"snapshot").status_code,403)
        self.restore()
        self.assertIsNotNone(self.c.get(URL+"snapshot?user_id="+trader["id"]).json()["wallets"]["DEMO"]["position"])
        self.c.post(URL+"users/"+trader.pop("id"),json={**trader,"active":False}).raise_for_status()
        self.assertEqual(self.c.post(URL+"auth/login",json=dict(login="second",password=PASSWORD)).status_code,401)


    def test_revocation_and_origins(self):
        trader = self.create("worker")
        self.login("worker")
        token = self.c.cookies[cookie()]
        with self.assertRaises(WebSocketDisconnect):
            with self.c.websocket_connect(URL+"events",headers={"origin":"https://evil.test"}):
                pass
        with self.c.websocket_connect(URL+"events") as ws:
            ws.receive_json()
            self.restore()
            self.c.post(URL+"users/"+trader.pop("id"),json={**trader,"role":"VIEWER"}).raise_for_status()
            with self.assertRaises(WebSocketDisconnect):
                ws.receive_json()
        self.c.cookies.clear()
        self.c.cookies.set(cookie(),token)
        self.assertEqual(self.c.get(URL+"snapshot").status_code,401)
        expired = jwt.encode({"sub":self.owner["id"],"exp":1,"jti":"x"},os.environ["JWT_SECRET"],algorithm="HS256")
        self.c.cookies.set(cookie(),expired)
        self.assertEqual(self.c.get(URL+"auth/me").status_code,401)

    def test_legacy_ledger_migration(self):
        from config.import_desk import transfer
        from models.accounts import User
        from models.trading import wallets, results
        from sqlalchemy import select
        import json
        uid = self.owner["id"]
        data = {name:[] for name in ("events","requests","guardian","guardian_commands","guardian_events",
                                     "audit","screen_profiles","screen_inputs")}
        data.update(ledger_owner=[dict(id=1,user_id=uid)],wallets=[dict(id="DEMO",state='{"cash":"4321"}')],
                    screens=[dict(id="abc",payload='{"id":"abc","status":"COMPLETED"}')],
                    screen_rows=[dict(scan="abc",symbol="AAA",bars="large old chart",
                                     payload=json.dumps(dict(scanId="abc",symbol="AAA",price=22)))])
        with app.state.db.begin() as db:
            other=uuid4().hex
            db.add(User(id=other,username="migration",email="import@example.org",role="TRADER",password_hash="!"))
            db.flush()
            with self.assertRaisesRegex(RuntimeError,"Wrong source"):
                transfer(db,other,data)
            data["ledger_owner"][0]["user_id"]=other
            transfer(db,other,data)
            self.assertEqual(db.scalar(select(wallets.c.state).where(wallets.c.user_id==other)),{"cash":"4321"})
            self.assertEqual(db.scalar(select(results.c.metrics).where(results.c.user_id==other)),{"price":22})
            with self.assertRaisesRegex(RuntimeError,"already contains"):
                transfer(db,other,data)


def fixture_wallet(path):
    from config.database import create_engine_for_database
    from models.accounts import Base,User
    from modules.M3_decision_engine.session.paper import PaperBroker
    from sqlalchemy.pool import NullPool
    engine=create_engine_for_database(path,poolclass=NullPool)
    Base.metadata.create_all(engine)
    uid="1"*32
    with engine.begin() as c:
        c.execute(User.__table__.insert().prefix_with("OR IGNORE").values(id=uid,
            username="fixture",email="fixture@example.org",password_hash="!",role="TRADER"))
    return PaperBroker(engine,uid)
