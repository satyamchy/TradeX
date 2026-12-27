import os
import re

import jwt
import pytest
from jsonschema import Draft202012Validator
from regression_plugin import hits
from starlette.websockets import WebSocketDisconnect
from test_auth import URL, app, authenticated, cookie

schema = app.openapi()
routes = [(m.upper(), p) for p, ops in schema["paths"].items() for m in ops]
routes.extend([("GET", "/scanner"), ("WS", URL + "events")])


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as env:
        env.setenv("TRADEX_LEDGER", str(tmp_path_factory.mktemp("api") / "wallet.db"))
        with authenticated(app) as c:
            yield c


@pytest.mark.parametrize("method,path", routes)
def test_boundary(client, method, path, monkeypatch):
    monkeypatch.setattr(client, "_cookies", type(client.cookies)())
    if method == "WS":
        with pytest.raises(WebSocketDisconnect) as error:
            with client.websocket_connect(path):
                pytest.fail("anonymous socket accepted")
        hits["WS " + path] = {error.value.code}
        assert error.value.code == 4401
        return
    r = client.request(method, re.sub("{[^}]+}", "1", path), follow_redirects=False)
    if path == "/scanner":
        assert r.status_code == 307 and r.headers["location"] == "/#/scanner"
    elif path == URL + "auth/login":
        assert r.status_code == 422 and r.json()["detail"]
    else:
        assert r.status_code == 401 and r.json()["detail"] == "Sign in required"


def test_mutation_boundaries_and_required_inputs(client):
    for path, operations in schema["paths"].items():
        url = re.sub("{[^}]+}", "unknown", path)
        for method, operation in operations.items():
            if method == "post":
                for headers in ({"origin":"https://untrusted.example.org"},{"x-tradex":"invalid"}):
                    assert client.post(url,headers=headers).status_code==403, path
                if operation.get("requestBody",{}).get("required"):
                    assert client.post(url).status_code==422, path
                    broken=client.post(url,content=b"{",headers={"content-type":"application/json"})
                    assert broken.status_code==422, path
            for param in operation.get("parameters",[]):
                if method!="get" or param["in"]!="query":
                    continue
                if param.get("required"):
                    assert client.get(url).status_code==422, path
                if param["schema"].get("type")=="integer":
                    assert client.get(url,params={param["name"]:"invalid"}).status_code==422, path


def test_expired(client, monkeypatch):
    key = os.environ["JWT_SECRET"]
    claims = jwt.decode(client.cookies[cookie()], key, algorithms=["HS256"])
    monkeypatch.setattr(client, "_cookies", type(client.cookies)())
    client.cookies.set(
        cookie(), jwt.encode(dict(claims, exp=1), key, algorithm="HS256")
    )
    assert client.get(URL + "auth/me").status_code == 401


@pytest.mark.parametrize(
    "path",
    [
        "auth/me",
        "health",
        "snapshot",
        "activity",
        "users",
        "strategies",
        "scanner/universes",
        "scanner/strategies",
        "scanner/profiles",
        "strategy-settings",
        "schedule",
    ],
)
def test_owner(client, path):
    r = client.get(URL + path)
    assert r.status_code == 200 and r.json()
    spec = schema["paths"][URL + path]["get"]["responses"]["200"]
    Draft202012Validator(
        {
            **spec["content"]["application/json"]["schema"],
            "components": schema["components"],
        }
    ).validate(r.json())
    if path == "auth/me":
        assert r.json()["role"] == "OWNER"
        flags = r.json()["controls"]
        assert set(flags) == {"trading", "selling", "buying", "ai_analysis"}
        assert all(type(value) is bool for value in flags.values())
    elif path == "scanner/strategies":
        from schemas.m1_discovery_schema import Profile
        assert Profile.model_validate(r.json()["defaults"]) == Profile()
        assert set(r.json()["rows"]) == {"Momentum", "Unusual volume", "EMA 50 > 200", "Breakout"}
    elif path == "snapshot":
        data = r.json()
        assert isinstance(data["account"]["status"], str)
        assert set(data["wallets"]) == {"DEMO", "NSE"}
        assert type(data["session"]) is bool


def test_quotes(client, monkeypatch):
    from modules.M2_tradingagents.analysis.market import Market

    def quotes(self, symbols):
        assert symbols == ["DEMO"]
        return [{"symbol": "DEMO", "price": 100}]

    monkeypatch.setattr(Market, "quotes", quotes)
    r = client.post(URL + "quotes", json={"symbols": ["DEMO"]})
    assert r.status_code == 200 and r.json()["rows"][0]["price"] == 100
    assert client.post(URL + "quotes", json={"symbols": []}).status_code == 422


def test_reconnect(client):
    for _ in range(2):
        with client.websocket_connect(
            URL + "events", headers={"origin": "http://testserver"}
        ) as ws:
            assert "account" in ws.receive_json()
            hits.setdefault("WS " + URL + "events", set()).add(101)


@pytest.mark.parametrize("failure,code", [(PermissionError,403),(BlockingIOError,429),(ConnectionError,503)])
def test_quote_errors_are_distinct_and_sanitized(client,monkeypatch,failure,code):
    from modules.M2_tradingagents.analysis.market import Market

    def denied(self,symbols):
        raise failure("private credentials")

    monkeypatch.setattr(Market,"quotes",denied)
    response=client.post(URL+"quotes",json={"symbols":["TCS"]})
    assert response.status_code == code
    assert "private credentials" not in response.text
