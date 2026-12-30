import pytest
from config.settings import trusted_hosts, trusted_origins
from fastapi.testclient import TestClient
from main import create_app


def test_render_probes_and_host_isolation(monkeypatch, tmp_path):
    monkeypatch.setattr("main.ROOT", tmp_path / "backend")
    monkeypatch.setenv("TRUSTED_HOSTS", "custom.example, api.example")
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "desk-test.onrender.com")
    monkeypatch.setattr("main.hosts", trusted_hosts())
    client = TestClient(create_app(), follow_redirects=False)
    for host in ("desk-test.onrender.com", "api.example", "127.0.0.1:10000", "localhost"):
        assert client.head("/", headers={"host": host}).status_code == 200
        ping = client.get("/ping", headers={"host": host})
        assert ping.status_code == 200
        assert ping.json() == {"service": "TradeX", "status": "ok"}
        assert ping.headers["cache-control"] == "no-store"
        response = client.get("/scanner", headers={"host": host})
        assert response.status_code == 200
        assert response.json()["status"] == "ok"
    response = client.get("/scanner", headers={"host": "other.onrender.com"})
    assert response.status_code == 400
    assert response.text == "Invalid host header"


@pytest.mark.parametrize("bundled", [False, True])
def test_scanner_redirect_only_with_dashboard(monkeypatch, tmp_path, bundled):
    monkeypatch.setattr("main.ROOT", tmp_path / "backend")
    monkeypatch.setattr("main.hosts", ["desk-test.onrender.com"])
    dist = tmp_path / "frontend" / "dist"
    if bundled:
        dist.mkdir(parents=True)
        (dist / "index.html").write_text("TradeX dashboard")
    client = TestClient(create_app(), base_url="https://desk-test.onrender.com", follow_redirects=True)
    assert client.get("/").status_code == 200
    response = client.get("/scanner")
    assert [item.status_code for item in response.history] == ([307] if bundled else [])
    assert response.status_code == 200
    if bundled:
        assert response.text == "TradeX dashboard"
    else:
        assert response.json() == {"service": "TradeX", "status": "ok"}


def test_login_preflight_normalizes_configured_origins(monkeypatch):
    origin = "https://trade-x-sable-ten.vercel.app"
    monkeypatch.setenv("TRUSTED_ORIGINS", f"http://localhost:5173, {origin}/ ")
    monkeypatch.setattr("main.origins", trusted_origins())
    monkeypatch.setattr("main.hosts", ["testserver"])
    client = TestClient(create_app())
    headers = {"Origin": origin, "Access-Control-Request-Method": "POST",
               "Access-Control-Request-Headers": "content-type,x-tradex"}
    response = client.options("/api/v1/auth/login", headers=headers)
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    headers["Origin"] = origin + ".example.org"
    assert client.options("/api/v1/auth/login", headers=headers).status_code == 400
