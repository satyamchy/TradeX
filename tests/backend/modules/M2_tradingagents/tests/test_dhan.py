import json
from dataclasses import replace
from datetime import date

import pandas as pd
import pytest
import requests

from modules.M2_tradingagents import dhan_data
from modules.M2_tradingagents.dhan_data import (
    DhanHistoricalClient, DhanNoData, DhanNotConfigured, DhanPlan, DhanUnavailable,
)
from modules.M2_tradingagents.schemas import AnalysisRequest, BatchAnalysisRequest
from modules.M2_tradingagents.service import TradingAgentsService

from .conftest import FakeGraph
from .dhan_fakes import FAKE_TOKEN, FakeResponse, FakeSession

PLAN = DhanPlan(ticker="RELIANCE.NS", security_id="2885", exchange_segment="NSE_EQ", run_id="RUN1")


@pytest.fixture(autouse=True)
def dhan_env(monkeypatch):
    monkeypatch.setenv("DHAN_ACCESS_TOKEN", FAKE_TOKEN)
    monkeypatch.setenv("DHAN_CLIENT_ID", "1000")
    monkeypatch.setattr(DhanHistoricalClient, "min_interval", 0)
    sleeps = []
    monkeypatch.setattr(dhan_data.time, "sleep", sleeps.append)
    dhan_data.clear_cache()
    yield sleeps
    dhan_data.clear_cache()
    dhan_data.uninstall()


# ------------------------------------------------------------------ client


def test_epoch_timestamps_become_ist_dates():
    # 1326220200 is the first candle in Dhan's own docs example: IST midnight of 2012-01-11
    body = {"open": [1, 2], "high": [2, 3], "low": [1, 1], "close": [1.5, 2.5], "volume": [10, 20],
            "timestamp": [1326220200, 1326306600]}
    frame = DhanHistoricalClient._parse(FakeResponse(200, body))
    assert [d.date() for d in frame["Date"]] == [date(2012, 1, 11), date(2012, 1, 12)]
    assert list(frame.columns) == ["Date", "Open", "High", "Low", "Close", "Volume"]


def test_request_matches_the_dhan_docs():
    session = FakeSession()
    DhanHistoricalClient(session).daily(PLAN, date(2026, 1, 1), date(2026, 1, 10))
    call = session.calls[0]
    assert call["url"] == "https://api.dhan.co/v2/charts/historical"
    assert call["body"] == {"securityId": "2885", "exchangeSegment": "NSE_EQ", "instrument": "EQUITY",
                            "expiryCode": 0, "oi": False, "fromDate": "2026-01-01", "toDate": "2026-01-10"}
    assert call["headers"]["access-token"] == FAKE_TOKEN and call["headers"]["client-id"] == "1000"


@pytest.mark.parametrize("status,exc", [(401, DhanNotConfigured), (403, DhanNotConfigured), (400, DhanNoData)])
def test_http_errors_map_to_dhan_errors(status, exc):
    session = FakeSession(status=status)
    with pytest.raises(exc):
        DhanHistoricalClient(session).daily(PLAN, date(2026, 1, 1), date(2026, 1, 10))
    assert len(session.calls) == 1            # never retried


@pytest.mark.parametrize("status", [429, 500, 503])
def test_throttling_and_server_errors_are_retried_then_unavailable(status, dhan_env):
    session = FakeSession(status=status)
    with pytest.raises(DhanUnavailable):
        DhanHistoricalClient(session).daily(PLAN, date(2026, 1, 1), date(2026, 1, 10))
    assert len(session.calls) == 3 and dhan_env == [0.5, 1.0]


def test_network_errors_are_unavailable():
    session = FakeSession(error=requests.Timeout("slow"))
    with pytest.raises(DhanUnavailable, match="Timeout"):
        DhanHistoricalClient(session).daily(PLAN, date(2026, 1, 1), date(2026, 1, 10))


def test_missing_token_is_not_configured(monkeypatch):
    monkeypatch.delenv("DHAN_ACCESS_TOKEN")
    with pytest.raises(DhanNotConfigured):
        DhanHistoricalClient(FakeSession()).daily(PLAN, date(2026, 1, 1), date(2026, 1, 10))
    assert not dhan_data.has_credentials()


def test_error_text_never_leaks_the_token():
    session = FakeSession(status=500, text=f"gateway said Bearer {FAKE_TOKEN} and {FAKE_TOKEN}")
    with pytest.raises(DhanUnavailable) as caught:
        DhanHistoricalClient(session).daily(PLAN, date(2026, 1, 1), date(2026, 1, 10))
    assert FAKE_TOKEN not in str(caught.value) and "REDACTED" in str(caught.value)


def test_malformed_and_empty_replies():
    with pytest.raises(DhanNoData):
        DhanHistoricalClient._parse(FakeResponse(200, {"open": [1], "high": [], "low": [], "close": [], "volume": [], "timestamp": []}))
    empty = DhanHistoricalClient._parse(FakeResponse(200, {"open": [], "high": [], "low": [], "close": [], "volume": [], "timestamp": []}))
    assert empty.empty


def test_one_download_per_stock_per_range(monkeypatch):
    session = FakeSession()
    monkeypatch.setattr(dhan_data, "_SESSION", session)
    first = dhan_data.get_daily_frame(PLAN, date(2026, 1, 9))
    second = dhan_data.get_daily_frame(PLAN, date(2026, 1, 9))
    assert len(session.calls) == 1 and first.equals(second) and len(first) > 1000   # ~5 years of daily candles
    assert session.calls[0]["body"]["toDate"] == "2026-01-10"                         # non-inclusive end -> includes the 9th


# ------------------------------------------------------------------ routing into upstream


@pytest.fixture
def routed(monkeypatch):
    """Upstream loaders replaced by recorders BEFORE install(), so we can see when Yahoo is used."""
    from tradingagents.dataflows.vendors.yahoo import market, snapshot

    yahoo_calls = []

    def fake_yahoo(symbol, as_of_date, fill_gaps=True):
        yahoo_calls.append(symbol)
        return pd.DataFrame({"Date": [pd.Timestamp(as_of_date)], "Open": [1.0], "High": [1.0], "Low": [1.0],
                             "Close": [1.0], "Volume": [1]})

    monkeypatch.setattr(market, "load_ohlcv", fake_yahoo)
    monkeypatch.setattr(snapshot, "load_ohlcv", fake_yahoo)
    session = FakeSession()
    monkeypatch.setattr(dhan_data, "_SESSION", session)
    dhan_data.install()
    return market, snapshot, yahoo_calls, session


def test_the_runs_own_stock_reads_dhan_everything_else_reads_yahoo(routed):
    from tradingagents.dataflows.config import run_config

    market, snapshot, yahoo_calls, session = routed
    with run_config({"m2_dhan": PLAN.to_config()}):
        frame = snapshot.load_ohlcv("RELIANCE.NS", "2026-01-09", fill_gaps=False)
        assert yahoo_calls == [] and len(session.calls) == 1 and frame["Date"].iloc[-1] <= pd.Timestamp("2026-01-09")
        assert set(frame.columns) >= {"Date", "Open", "High", "Low", "Close", "Volume"}
        market.load_ohlcv("^NSEI", "2026-01-09")                     # the LLM asked for a different symbol
        market.load_ohlcv("TCS.NS", "2026-01-09")
        assert yahoo_calls == ["^NSEI", "TCS.NS"] and len(session.calls) == 1


def test_without_a_dhan_plan_nothing_changes(routed):
    market, _, yahoo_calls, session = routed
    market.load_ohlcv("RELIANCE.NS", "2026-01-09")
    assert yahoo_calls == ["RELIANCE.NS"] and session.calls == []


def test_install_is_idempotent_and_reversible(routed):
    from tradingagents.dataflows import router

    market, snapshot, *_ = routed
    wrapper = market.load_ohlcv
    dhan_data.install()
    assert market.load_ohlcv is wrapper and not getattr(wrapper.__wrapped__, "_m2_routed", False)
    assert "dhan" in router.VENDOR_METHODS["get_stock_data"]
    dhan_data.uninstall()
    assert not getattr(market.load_ohlcv, "_m2_routed", False) and "dhan" not in router.VENDOR_METHODS["get_stock_data"]


def test_dhan_failure_falls_back_to_yahoo_and_is_counted(routed, monkeypatch):
    from tradingagents.dataflows.config import run_config

    market, _, yahoo_calls, _ = routed
    monkeypatch.setattr(dhan_data, "_SESSION", FakeSession(status=401))
    dhan_data.begin_run("RUN1")
    with run_config({"m2_dhan": PLAN.to_config()}):
        market.load_ohlcv("RELIANCE.NS", "2026-01-09")
    stats = dhan_data.end_run("RUN1")
    assert yahoo_calls == ["RELIANCE.NS"] and len(stats.failures) == 1 and "expired" in stats.failures[0]


def test_dhan_failure_without_fallback_raises_a_typed_error(routed, monkeypatch):
    from tradingagents.dataflows.config import run_config
    from tradingagents.dataflows.errors import VendorNotConfiguredError

    market, _, yahoo_calls, _ = routed
    monkeypatch.setattr(dhan_data, "_SESSION", FakeSession(status=401))
    with run_config({"m2_dhan": replace(PLAN, fallback=False).to_config()}):
        with pytest.raises(VendorNotConfiguredError):
            market.load_ohlcv("RELIANCE.NS", "2026-01-09")
    assert yahoo_calls == []


def test_stock_data_vendor_output_and_scope(routed):
    from tradingagents.dataflows.config import run_config
    from tradingagents.dataflows.errors import VendorNotConfiguredError

    with run_config({"m2_dhan": PLAN.to_config()}):
        text = dhan_data.get_dhan_stock_data("RELIANCE.NS", "2026-01-05", "2026-01-09")
        with pytest.raises(VendorNotConfiguredError):               # not the run's stock -> router moves to Yahoo
            dhan_data.get_dhan_stock_data("INFY.NS", "2026-01-05", "2026-01-09")
    lines = text.strip().splitlines()
    assert lines[0] == "# Stock data for RELIANCE.NS from 2026-01-05 to 2026-01-09"
    assert lines[1].startswith("# Source: Dhan") and lines[2] == "# Total records: 5"
    assert lines[4] == "Date,Open,High,Low,Close,Volume" and lines[5].startswith("2026-01-05,")
    with pytest.raises(VendorNotConfiguredError):                   # no plan at all
        dhan_data.get_dhan_stock_data("RELIANCE.NS", "2026-01-05", "2026-01-09")


# ------------------------------------------------------------------ service gating (env / role / data)


def dhan_service(settings, sleeps, **changes):
    return TradingAgentsService(replace(settings, **changes), graph_factory=FakeGraph, sleep=sleeps.append)


def run_request(service, **kw):
    return service.analyze(AnalysisRequest(**({"symbol": "RELIANCE", "security_id": "2885"} | kw)))


def test_dhan_is_off_unless_the_env_switch_is_on(settings, sleeps):
    result = run_request(dhan_service(settings, sleeps), use_dhan=True)          # M2_DHAN_ENABLED is false
    assert result.data_source == "YAHOO" and "m2_dhan" not in FakeGraph.instances[0].config
    assert result.warnings[0].startswith("DHAN_DISABLED")


@pytest.mark.parametrize("request_kw,change,expected_warning", [
    ({"symbol": "RELIANCE.NS", "security_id": None}, {}, "numeric security_id"),
    ({"security_id": "abc"}, {}, "numeric security_id"),
    ({"symbol": "AZN.L"}, {}, "only NSE/BSE"),
])
def test_dhan_is_skipped_with_a_reason(settings, sleeps, request_kw, change, expected_warning):
    result = run_request(dhan_service(settings, sleeps, dhan_enabled=True), use_dhan=True, **request_kw)
    assert result.data_source == "YAHOO" and "m2_dhan" not in FakeGraph.instances[0].config
    assert expected_warning in result.warnings[0]


def test_dhan_skipped_without_token(settings, sleeps, monkeypatch):
    monkeypatch.delenv("DHAN_ACCESS_TOKEN")
    result = run_request(dhan_service(settings, sleeps, dhan_enabled=True), use_dhan=True)
    assert "DHAN_ACCESS_TOKEN is not set" in result.warnings[0] and result.data_source == "YAHOO"


def test_enabled_dhan_run_config_has_the_plan_but_no_secrets(settings, sleeps):
    result = run_request(dhan_service(settings, sleeps, dhan_enabled=True), use_dhan=True)
    config = FakeGraph.instances[0].config
    plan = config["m2_dhan"]
    assert (plan["ticker"], plan["security_id"], plan["exchange_segment"], plan["run_id"]) == \
           ("RELIANCE.NS", "2885", "NSE_EQ", result.analysis_id)
    assert config["data_vendors"]["core_stock_apis"] == "dhan,yfinance" and result.data_source == "DHAN"
    blob = json.dumps(config, default=str)
    assert FAKE_TOKEN not in blob and "DHAN_ACCESS_TOKEN" not in blob


def test_without_fallback_the_chain_is_dhan_only(settings, sleeps):
    run_request(dhan_service(settings, sleeps, dhan_enabled=True, dhan_fallback_to_yahoo=False), use_dhan=True)
    assert FakeGraph.instances[0].config["data_vendors"]["core_stock_apis"] == "dhan"


def test_use_by_default_and_explicit_override(settings, sleeps):
    service = dhan_service(settings, sleeps, dhan_enabled=True, dhan_use_by_default=True)
    run_request(service)                                    # request says nothing -> env default (Dhan)
    run_request(service, use_dhan=False)                    # request says no -> Yahoo
    assert "m2_dhan" in FakeGraph.instances[0].config and "m2_dhan" not in FakeGraph.instances[1].config


class DhanFailingGraph(FakeGraph):
    def propagate(self, ticker, trade_date):
        dhan_data._record(self.config["m2_dhan"]["run_id"], failure="VendorUnavailableError: Dhan: HTTP 503")
        return super().propagate(ticker, trade_date)


def test_fallback_is_reported(settings, sleeps):
    service = TradingAgentsService(replace(settings, dhan_enabled=True), graph_factory=DhanFailingGraph, sleep=sleeps.append)
    result = run_request(service, use_dhan=True)
    assert result.data_source == "DHAN_WITH_YAHOO_FALLBACK" and result.rating == "BUY"
    assert any(w.startswith("DHAN_FALLBACK: VendorUnavailableError") for w in result.warnings)


def test_dhan_required_but_failed_fails_closed(settings, sleeps):
    service = TradingAgentsService(replace(settings, dhan_enabled=True, dhan_fallback_to_yahoo=False),
                                   graph_factory=DhanFailingGraph, sleep=sleeps.append)
    result = run_request(service, use_dhan=True)
    assert result.data_source == "DHAN_FAILED" and result.rating == "REVIEW"       # a BUY from the graph is overridden
    assert any(w.startswith("DHAN_DATA_UNAVAILABLE") for w in result.warnings)


def test_batch_carries_use_dhan_and_security_ids(settings, sleeps):
    service = dhan_service(settings, sleeps, dhan_enabled=True)
    batch = BatchAnalysisRequest(
        stocks=[{"symbol": "RELIANCE", "security_id": "2885"}, {"symbol": "TCS", "security_id": "11536"}, "INFY"],
        use_dhan=True)
    result = service.analyze_many(batch)
    assert [r.data_source for r in result.results] == ["DHAN", "DHAN", "YAHOO"]     # INFY has no security_id
