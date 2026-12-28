"""Run with backend Python. Uses a new disposable local PostgreSQL cluster only."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
from cryptography.fernet import Fernet

root = Path(__file__).resolve().parents[1]
bin_dir = Path(os.environ.get("PG_BIN", "C:/Program Files/PostgreSQL/18/bin"))
sys.path.insert(0, str(root / "backend"))


def verify():
    from fastapi.testclient import TestClient
    from main import app, create_app
    from sqlalchemy import inspect
    from config.database import connect
    engine=connect().kw["bind"]
    assert engine.url.host=="127.0.0.1" and engine.url.username=="testdb"
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE SCHEMA auth; CREATE ROLE anon; CREATE ROLE authenticated")
    engine.dispose()
    origin = "https://desk.example.org"
    headers = {"Origin": origin, "X-TradeX": "local"}
    for cycle in range(2):
        with TestClient(app, base_url="https://api.example.org") as c:
            from config.worker import single_worker, LedgerBusy
            try:
                with single_worker(app.state.db.kw["bind"]):
                    raise AssertionError("Duplicate PostgreSQL worker")
            except LedgerBusy:
                pass
            tables = inspect(app.state.db.kw["bind"]).get_table_names()
            with app.state.db.kw["bind"].connect() as conn:
                assert conn.exec_driver_sql("SELECT count(*) FROM pg_tables WHERE schemaname='public' AND NOT rowsecurity").scalar()==0
                assert not conn.exec_driver_sql("SELECT has_table_privilege('anon','users','SELECT')").scalar()
            assert "stock_analyses" in tables and "desk_positions" in tables
            url = "/api/v1/auth/login"
            pre = c.options(url, headers={"Origin":origin,"Access-Control-Request-Method":"POST",
                "Access-Control-Request-Headers":"Content-Type, X-TradeX"})
            assert pre.status_code==200 and pre.headers["access-control-allow-origin"]==origin
            assert pre.headers["access-control-allow-credentials"]=="true"
            assert c.post(url,headers={**headers,"Origin":"https://other.example.org"}).status_code==403
            login = c.post(url,json={"login":"testowner","password":os.environ["OWNER_PASSWORD"]},headers=headers)
            assert login.status_code==200,login.status_code
            assert all(x in login.headers["set-cookie"].lower() for x in ("__host-tradex","secure","httponly","samesite=none"))
            assert c.get("/api/v1/health",headers=headers).json()["execution"]=="PAPER"
            profiles="/api/v1/scanner/profiles"
            if cycle==0:
                assert c.post(profiles,json={"name":"retained","config":{"symbols":["AAA"],"mode":"MANUAL"}},headers=headers).status_code==200
                start=c.post("/api/v1/command",headers=headers,json={"action":"Start","key":str(__import__("uuid").uuid4()),"config":{}})
                assert start.status_code==200,start.status_code
                for _ in range(35):
                    state=c.post("/api/v1/command/advance",headers=headers).json()
                    if state["pending"]:
                        break
                assert state["pending"]["side"]=="BUY"
                approval={"action":"Approve","approval":state["pending"]["approval"],"session_id":state["id"],"key":str(__import__("uuid").uuid4())}
                trade=c.post("/api/v1/command",headers=headers,json=approval)
                assert trade.status_code==200,trade.status_code
                position=trade.json()["position"]
                assert position["quantity"]>0
            else:
                assert "retained" in c.get(profiles,headers=headers).json()["profiles"]
                from modules.M3_decision_engine.session.trading import snapshot
                state=snapshot(next(iter(app.state.desks.items.values())))
                assert state["position"]["journey_id"]==position["journey_id"]
                c.post("/api/v1/command",headers=headers,json=approval)
                assert snapshot(next(iter(app.state.desks.items.values())))["position"]["quantity"]==position["quantity"]
            print("Authenticated PostgreSQL paper desk cycle",cycle+1,"tables",len(tables),flush=True)


    import time
    os.environ["RENDER_EXTERNAL_HOSTNAME"] = "desk-test.onrender.com"
    replacement = create_app()
    with TestClient(replacement, base_url="https://api.example.org") as new:
        successor = create_app()
        with TestClient(successor, base_url="https://api.example.org") as standby:
            assert standby.get("/").status_code == 200
            assert standby.post(url, json={"login":"testowner","password":os.environ["OWNER_PASSWORD"]}, headers=headers).status_code == 200
            assert standby.get("/api/v1/auth/me").status_code == 200
            assert standby.get("/api/v1/health").status_code == 503
            assert standby.post("/api/v1/command", headers=headers, json=approval).status_code == 503
            assert not successor.state.desks.items and replacement.state.desks.ready
        assert new.get("/").status_code == 200

    from contextlib import ExitStack
    with ExitStack() as stack:
        old = ExitStack()
        stack.enter_context(old)
        old.enter_context(TestClient(create_app(), base_url="https://api.example.org"))
        client = stack.enter_context(TestClient(create_app(), base_url="https://api.example.org"))
        assert not client.app.state.desks.ready
        assert client.post(url,json={"login":"testowner","password":os.environ["OWNER_PASSWORD"]},headers=headers).status_code == 200
        assert client.get("/api/v1/health").status_code == 503
        old.close()
        for _ in range(100):
            if client.app.state.desks.ready:
                break
            time.sleep(.1)
        assert client.app.state.desks.ready and len(client.app.state.desks.items) == 1
        assert client.get("/api/v1/health").json()["execution"] == "PAPER"
        print("PostgreSQL standby, shutdown and takeover passed")
    engine.dispose()


if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="tradex-pg-") as folder:
        data = Path(folder)/"cluster"
        password = secrets.token_hex(25)
        pw = Path(folder)/"pw"
        pw.write_text(password)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        subprocess.run([bin_dir/"initdb.exe","-D",data,"-U","testdb","--encoding=UTF8","--locale=C",
                        "--auth=scram-sha-256","--pwfile",pw],check=True,stdout=subprocess.DEVNULL)
        ctl=[bin_dir/"pg_ctl.exe","-D",data,"-w"]
        subprocess.run([*ctl,"-l",Path(folder)/"postgres.log","-o",f"-h 127.0.0.1 -p {port}","start"],check=True)
        try:
            for key in list(os.environ):
                if key.startswith(("DHAN_","M2_")):
                    del os.environ[key]
            os.environ.update(PYTHON_DOTENV_DISABLED="1",APP_ENV="production",APP_DEBUG="false",
                JWT_SECRET=secrets.token_hex(40),CREDENTIALS_KEY=Fernet.generate_key().decode(),
                SESSION_SECRET=secrets.token_hex(32),COOKIE_SECURE="true",TRUSTED_ORIGINS="https://desk.example.org",
                TRUSTED_HOSTS="api.example.org",TRADING_MODE="paper",LIVE_TRADING_ENABLED="false",
                OWNER_USERNAME="testowner",OWNER_EMAIL="testowner@example.org",OWNER_PASSWORD=secrets.token_hex(20),
                DATABASE_URL=f"postgresql+psycopg://testdb:{password}@127.0.0.1:{port}/postgres")
            verify()
        finally:
            subprocess.run([*ctl,"stop","-m","fast"],check=True)
