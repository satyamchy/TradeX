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
from app.desk.main import app, hosts, origins
from controller.auth_controller import attempts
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
        self.enterContext(patch("app.desk.broker.DhanBroker.account",return_value={"status":"Offline"}))
        trader = self.create("second")
        self.create("observe","VIEWER",dashboard_id=self.owner["id"])
        self.create("blocked","VIEWER")
        self.c.post(URL+"paper",json=dict(wallet="DEMO",action="BUY",quantity=5,key=str(uuid4()))).raise_for_status()
        with patch("app.desk.broker.DhanBroker.read",return_value={"dhanClientId":"123456"}):
            body = dict(client="123456",token="fake-token-value")
            self.c.post(URL+"broker",json=body).raise_for_status()
            self.login("second")
            self.assertEqual(self.c.post(URL+"broker",json={**body,"token":"second-fake-token"}).status_code,409)
            self.assertEqual(self.c.post(URL+"broker",json={**body,"client":"456789"}).status_code,400)
        with patch("app.desk.broker.DhanBroker.read",return_value={"dhanClientId":"456789"}):
            self.assertEqual(self.c.post(URL+"broker",json={**body,"client":"456789"}).status_code,409)
        self.assertEqual(self.c.post(URL+"broker",json={**body,"user_id":self.owner["id"]}).status_code,422)
        self.assertEqual(self.c.get(URL+"users").status_code,403)
        self.assertIsNone(self.c.get(URL+"snapshot?user_id="+self.owner["id"]).json()["wallets"]["DEMO"]["position"])
        self.assertEqual(self.c.get(URL+"activity").json()["rows"],[])
        self.assertEqual(self.c.get(URL+"guardian").json()["rows"],[])
        self.login("observe")
        for name in ["paper","broker","guardian","scanner/run","users"]:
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
    from app.shared.database import create_engine_for_database
    from models.accounts import Base,User
    from app.desk.paper import PaperBroker
    from sqlalchemy.pool import NullPool
    engine=create_engine_for_database(path,poolclass=NullPool)
    Base.metadata.create_all(engine)
    uid="1"*32
    with engine.begin() as c:
        c.execute(User.__table__.insert().prefix_with("OR IGNORE").values(id=uid,
            username="fixture",email="fixture@example.org",password_hash="!",role="TRADER"))
    return PaperBroker(engine,uid)
