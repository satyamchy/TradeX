import json
import os
import re
import socket
import time
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from curl_cffi import requests as curl_requests

connect = socket.socket.connect


def local(sock, addr):
    assert addr[0] in ("127.0.0.1", "::1"), addr
    return connect(sock, addr)


def offline(*args, **kwargs):
    raise AssertionError("External curl requests disabled during regression")


curl_requests.Session.request = offline
socket.socket.connect = local
hits = {}
durations = {}


@pytest.fixture(autouse=True)
def monitor(monkeypatch):
    send = TestClient.send

    def timed(client, request, **kw):
        start = time.perf_counter()
        r = send(client, request, **kw)
        ms = (time.perf_counter() - start) * 1000
        hits.setdefault(request.method + " " + request.url.path, set()).add(
            r.status_code
        )
        durations.setdefault(request.method+" "+request.url.path,[]).append(round(ms,2))
        assert ms <= float(os.getenv("TRADEX_MAX_MS", "5000")), (request.url.path, ms)
        return r

    monkeypatch.setattr(TestClient, "send", timed)


def pytest_sessionfinish(session):
    from test_contract import routes

    report = {}
    timings = {}
    for method, path in routes:
        key = method + " " + path
        pattern = re.sub("{[^}]+}", "[^/]+", key)
        samples = [v for name,values in durations.items() if re.fullmatch(pattern,name) for v in values]
        timings[key] = {"requests":len(samples),"max_ms":max(samples,default=None)}
        report[key] = sorted(
            {s for k in hits if re.fullmatch(pattern, k) for s in hits[k]}
        )
    Path(os.environ["REPORT_DIR"],"timings.json").write_text(json.dumps(timings))
    Path(os.environ["REPORT_DIR"], "api.json").write_text(json.dumps(report))


def serve():
    import uvicorn
    from modules.M2_tradingagents.analysis import research

    def generate(cfg, prompt, model, tokens):
        assert cfg["provider"] == "Groq" and model == "fixture"
        return dict(report="Synthetic fixture report", tokens=10, estimatedUSD=0)

    from modules.M1_stock_selection import discovery
    from modules.M1_stock_selection.scanner import providers, service
    from test_scanner import NOW, candles

    def universe(_self,_n):
        return {s:dict(symbol=s,company="Alpha "+s,sector="Tech") for s in ("AAA","BBB","CCC")},"fixture"

    def history(_self,symbols,minutes):
        assert minutes==5
        return {s:candles() for s in symbols}

    discovery.now_ist = service.now_ist = lambda: NOW
    providers.Universe.load = universe
    service.Yahoo.fetch = history
    research.generate = generate
    uvicorn.run("main:app", port=18764)
