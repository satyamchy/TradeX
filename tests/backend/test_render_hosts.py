from fastapi.testclient import TestClient

from config.settings import trusted_hosts
from main import create_app


def test_render_probes_and_host_isolation(monkeypatch):
    monkeypatch.setenv("TRUSTED_HOSTS", "custom.example, api.example")
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "desk-test.onrender.com")
    monkeypatch.setattr("main.hosts", trusted_hosts())
    client = TestClient(create_app(), follow_redirects=False)
    for host in ("desk-test.onrender.com", "api.example", "127.0.0.1:10000", "localhost"):
        assert client.head("/", headers={"host": host}).status_code == 200
        response = client.get("/scanner", headers={"host": host})
        assert response.status_code == 307
        assert response.headers["location"] == "/#/scanner"
    response = client.get("/scanner", headers={"host": "other.onrender.com"})
    assert response.status_code == 400
    assert response.text == "Invalid host header"
