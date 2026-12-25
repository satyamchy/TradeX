import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from modules.M2_tradingagents.router import create_router  # noqa: E402


@pytest.fixture
def client(service):
    app = FastAPI()
    app.include_router(create_router(service))
    return TestClient(app)


def test_analyze_then_fetch_result(client):
    body = client.post("/m2/analyze", json={"symbol": "RELIANCE", "analysis_profile": "INTRADAY"})
    assert body.status_code == 200
    data = body.json()
    assert data["rating"] == "BUY" and data["symbol"] == "RELIANCE.NS"
    assert client.get(f"/m2/results/{data['analysis_id']}").json() == data
    assert client.get("/m2/results/ANL_missing").status_code == 404


def test_batch_and_profiles(client):
    batch = client.post("/m2/analyze/batch", json={"stocks": [{"symbol": "TCS", "security_id": "11536"}, "INFY"]})
    assert batch.status_code == 200 and batch.json()["status"] == "SUCCESS" and batch.json()["total"] == 2
    assert {p["name"] for p in client.get("/m2/profiles").json()} == {"INTRADAY", "INTRADAY_LIGHT", "SWING", "RESEARCH"}


def test_bad_input_is_a_422(client):
    assert client.post("/m2/analyze", json={"symbol": "RELIANCE", "analysis_profile": "WEEKLY"}).status_code == 422


# ------------------------------------------------------------------ role gate for Dhan data


@pytest.fixture
def role_client(settings, sleeps, monkeypatch):
    from dataclasses import replace

    from modules.M2_tradingagents.service import TradingAgentsService

    from .conftest import FakeGraph
    from .dhan_fakes import FAKE_TOKEN

    monkeypatch.setenv("DHAN_ACCESS_TOKEN", FAKE_TOKEN)
    service = TradingAgentsService(replace(settings, dhan_enabled=True, dhan_use_by_default=True),
                                   graph_factory=FakeGraph, sleep=sleeps.append)
    app = FastAPI()
    app.include_router(create_router(service, can_use_dhan=lambda req: req.headers.get("x-role") == "trader"))
    yield TestClient(app)
    from modules.M2_tradingagents import dhan_data
    dhan_data.uninstall()


PAYLOAD = {"symbol": "RELIANCE", "security_id": "2885"}


def test_allowed_role_gets_dhan(role_client):
    from .conftest import FakeGraph

    body = role_client.post("/m2/analyze", json=PAYLOAD, headers={"x-role": "trader"})
    assert body.status_code == 200 and body.json()["data_source"] == "DHAN" and "m2_dhan" in FakeGraph.instances[-1].config


def test_other_roles_are_forced_onto_yahoo_even_if_dhan_is_the_default(role_client):
    from .conftest import FakeGraph

    body = role_client.post("/m2/analyze", json=PAYLOAD, headers={"x-role": "viewer"})
    assert body.status_code == 200 and body.json()["data_source"] == "YAHOO" and "m2_dhan" not in FakeGraph.instances[-1].config


def test_other_roles_asking_for_dhan_explicitly_get_403(role_client):
    assert role_client.post("/m2/analyze", json=PAYLOAD | {"use_dhan": True}, headers={"x-role": "viewer"}).status_code == 403
    batch = {"stocks": [PAYLOAD], "use_dhan": True}
    assert role_client.post("/m2/analyze/batch", json=batch, headers={"x-role": "viewer"}).status_code == 403
    assert role_client.post("/m2/analyze/batch", json={"stocks": [PAYLOAD]}, headers={"x-role": "viewer"}).json()["results"][0]["data_source"] == "YAHOO"
