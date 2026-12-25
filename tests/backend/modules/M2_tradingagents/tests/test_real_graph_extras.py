"""Real vendored LangGraph pipeline + scripted LLM: knowledge reaches every agent, and Dhan
candles feed the price tools. No network, no cost."""

from dataclasses import replace
from datetime import date

import pytest

from modules.M2_tradingagents import dhan_data
from modules.M2_tradingagents.dhan_data import DhanHistoricalClient
from modules.M2_tradingagents.schemas import AnalysisRequest
from modules.M2_tradingagents.service import TradingAgentsService

from tradingagents.dataflows import router
from tradingagents.dataflows.vendors.yahoo import market as yahoo_market

from .dhan_fakes import FAKE_TOKEN, FakeSession
from .test_real_graph_offline import TRADE_DATE, offline as offline_fixture

offline = offline_fixture

KNOWLEDGE = 'Rule: skip any stock with {"asm_stage": 4}. Also {curly} and {0} braces must survive.'


def run(service, **kw):
    request = AnalysisRequest(symbol="RELIANCE", analysis_date=date.fromisoformat(TRADE_DATE), **kw)
    return service.analyze(request)


def test_knowledge_reaches_every_agent_prompt_and_braces_are_safe(offline, settings):
    path = settings.data_dir / "knowledge" / "knowledge.txt"
    path.parent.mkdir(parents=True)
    path.write_text(KNOWLEDGE, encoding="utf-8")

    result = run(TradingAgentsService(replace(settings, save_reports=False)), analysis_profile="SWING")

    assert result.status == "COMPLETED", result.error
    assert result.knowledge.source == "file" and result.knowledge.chars == len(KNOWLEDGE)
    agent_prompts = [p for p in offline.seen if "RELIANCE.NS" in p]
    assert len(agent_prompts) >= 12                                   # analysts + debate + managers + trader + risk
    missing = [p[:80] for p in agent_prompts if '{"asm_stage": 4}' not in p]
    assert not missing, f"{len(missing)} prompts lacked the knowledge: {missing[:2]}"


def test_without_knowledge_file_prompts_are_untouched(offline, settings):
    result = run(TradingAgentsService(replace(settings, save_reports=False)))
    assert result.knowledge is None and not any("OPERATOR KNOWLEDGE" in p for p in offline.seen)


@pytest.fixture
def dhan_graph(offline, monkeypatch):
    """The REAL price tools (stock data, indicators, trader snapshot) are put back, because the shared
    ``offline`` fixture stubs them. Any Yahoo price download now fails loudly and is recorded."""
    from tradingagents.dataflows.vendors.yahoo import ohlcv, snapshot

    for method in router.VENDOR_METHODS:
        if method not in ("get_stock_data", "get_indicators"):
            for vendor in router.VENDOR_METHODS[method]:
                monkeypatch.setitem(router.VENDOR_METHODS[method], vendor, lambda *a, _m=method, **k: f"{_m} data")
    monkeypatch.setitem(router.VENDOR_METHODS["get_stock_data"], "yfinance", router.get_YFin_data_online)
    monkeypatch.setitem(router.VENDOR_METHODS["get_indicators"], "yfinance", router.get_stock_stats_indicators_window)
    monkeypatch.setattr(snapshot, "load_ohlcv", ohlcv.load_ohlcv)

    yahoo_prices = []

    class Ticker:
        info = {"longName": "Reliance"}

        def __init__(self, symbol):
            self.symbol = symbol

        def history(self, *a, **k):
            yahoo_prices.append(self.symbol)
            raise AssertionError("Yahoo price history must not be used when Dhan is active")

    monkeypatch.setattr(yahoo_market.yf, "Ticker", Ticker)
    monkeypatch.setenv("DHAN_ACCESS_TOKEN", FAKE_TOKEN)
    monkeypatch.setattr(DhanHistoricalClient, "min_interval", 0)
    session = FakeSession()
    monkeypatch.setattr(dhan_data, "_SESSION", session)
    dhan_data.clear_cache()
    yield session, yahoo_prices, offline
    dhan_data.clear_cache()
    dhan_data.uninstall()


def test_dhan_candles_feed_the_real_price_tools(dhan_graph, settings):
    session, yahoo_prices, model = dhan_graph
    service = TradingAgentsService(replace(settings, dhan_enabled=True, save_reports=False))
    result = run(service, security_id="2885", use_dhan=True)

    assert result.status == "COMPLETED", result.error
    assert result.data_source == "DHAN" and yahoo_prices == []          # Yahoo prices never touched
    assert len(session.calls) == 1 and session.calls[0]["body"]["securityId"] == "2885"   # ONE shared download
    seen = "\n".join(model.seen)
    assert "# Source: Dhan historical data API" in seen                  # the stock-data tool answered from Dhan
    assert "## rsi values from" in seen                                  # indicators were computed (on Dhan candles)
    assert result.research.technical_report and FAKE_TOKEN not in result.model_dump_json()


def test_dhan_outage_falls_back_to_yahoo_and_is_reported(dhan_graph, settings, monkeypatch):
    _, _, model = dhan_graph
    import pandas as pd
    from tradingagents.dataflows.vendors.yahoo import ohlcv

    frame = pd.DataFrame({"Date": pd.bdate_range(end=TRADE_DATE, periods=60), "Open": 100.0, "High": 101.0,
                          "Low": 99.0, "Close": 100.5, "Volume": 1_000_000})
    monkeypatch.setattr(dhan_data, "_SESSION", FakeSession(status=401))          # expired token
    monkeypatch.setattr(ohlcv, "load_ohlcv", lambda *a, **k: frame.copy())      # Yahoo answers instead
    monkeypatch.setattr(yahoo_market, "load_ohlcv", lambda *a, **k: frame.copy())
    from tradingagents.dataflows.vendors.yahoo import snapshot
    monkeypatch.setattr(snapshot, "load_ohlcv", lambda *a, **k: frame.copy())

    service = TradingAgentsService(replace(settings, dhan_enabled=True, save_reports=False))
    result = run(service, security_id="2885", use_dhan=True)

    assert result.status == "COMPLETED", result.error
    assert result.data_source == "DHAN_WITH_YAHOO_FALLBACK"
    assert any(w.startswith("DHAN_FALLBACK") and "expired" in w for w in result.warnings)
