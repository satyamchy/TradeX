import asyncio
from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from modules.M2_tradingagents.schemas import (
    AnalysisRequest, BatchAnalysisRequest, StockInput, ist_today,
)

from .conftest import FakeGraph, good_state


def req(**kw):
    return AnalysisRequest(**({"symbol": "RELIANCE"} | kw))


def test_successful_analysis_matches_the_module_3_contract(service, settings):
    result = service.analyze(req(security_id="2885"))
    data = result.model_dump(mode="json")

    assert result.status == "COMPLETED" and result.rating == "BUY" and result.source_rating == "Buy"
    assert data["symbol"] == "RELIANCE.NS" and data["base_symbol"] == "RELIANCE"
    assert data["exchange"] == "NSE" and data["security_id"] == "2885"
    assert data["analysis_id"].startswith("ANL_")
    assert set(data["research"]) == {
        "technical_report", "fundamental_report", "news_report", "sentiment_report",
        "bull_bear_analysis", "trader_plan", "risk_assessment"}
    assert data["final_decision"].startswith("**Rating**: Buy")
    assert data["analysts"] == ["market", "social", "news"]          # INTRADAY profile
    assert data["llm"]["quick_model"] == "q-model" and data["llm"]["deep_model"] == "d-model"
    assert data["error"] is None and data["duration_seconds"] >= 0
    assert result.report_path == f"reports/{result.analysis_id}/complete_report.html"
    assert (settings.data_dir / result.report_path).is_file()


def test_result_is_persisted_and_can_be_reloaded(service):
    result = service.analyze(req())
    assert service.get_result(result.analysis_id) == result
    assert [r.analysis_id for r in service.list_results()] == [result.analysis_id]
    assert service.get_result("../../etc/passwd") is None
    assert service.get_result("ANL_does_not_exist") is None


def test_config_passed_to_tradingagents(service, settings):
    service.analyze(req(analysis_profile="RESEARCH", analysts=["market", "news"]))
    graph = FakeGraph.instances[0]
    cfg = graph.config
    assert graph.selected_analysts == ["market", "news"]
    assert graph.ticker == "RELIANCE.NS" and graph.trade_date == ist_today().isoformat()
    assert cfg["llm_provider"] == "openai" and cfg["quick_think_llm"] == "q-model" and cfg["deep_think_llm"] == "d-model"
    assert cfg["max_debate_rounds"] == 2 and cfg["max_risk_discuss_rounds"] == 2
    assert cfg["max_tool_rounds"] == 12
    assert cfg["checkpoint_enabled"] is False
    assert cfg["results_dir"].startswith(str(settings.data_dir))
    assert cfg["memory_log_path"].startswith(str(settings.data_dir))
    assert cfg["data_vendors"]["fundamental_data"] == "yfinance"
    assert "RBI" in cfg["global_news_queries"][0]


def test_provider_switch_is_only_settings(tmp_path):
    from modules.M2_tradingagents.service import TradingAgentsService
    from modules.M2_tradingagents.settings import M2Settings

    s = M2Settings.from_env({"M2_LLM_PROVIDER": "google", "M2_QUICK_MODEL": "gemini-x",
                             "M2_DEEP_MODEL": "gemini-y", "M2_DEEP_PROVIDER": "anthropic",
                             "M2_DATA_DIR": str(tmp_path), "M2_MAX_PARALLEL": "3", "M2_SAVE_REPORTS": "no"})
    result = TradingAgentsService(s, graph_factory=FakeGraph).analyze(req())
    assert (s.max_parallel, s.save_reports) == (3, False) and result.report_path is None
    assert FakeGraph.instances[0].config["llm_provider"] == "google"
    llm = result.llm
    assert (llm.provider, llm.quick_provider, llm.deep_provider) == ("google", "google", "anthropic")


def test_review_rating_is_not_turned_into_hold(service):
    FakeGraph.outcomes = [(good_state(), "REVIEW")]
    result = service.analyze(req())
    assert result.status == "COMPLETED" and result.rating == "REVIEW"
    assert any(w.startswith("UPSTREAM_RATING_REVIEW") for w in result.warnings)


def test_transient_error_is_retried_with_backoff(service, sleeps):
    class RateLimitError(Exception):
        pass

    FakeGraph.outcomes = [RateLimitError("429"), RateLimitError("429"), (good_state(), "Sell")]
    result = service.analyze(req())
    assert result.status == "COMPLETED" and result.rating == "SELL"
    assert sleeps == [1.0, 2.0] and len(FakeGraph.instances) == 3
    assert [w.split(":")[0] for w in result.warnings] == ["RETRY_1", "RETRY_2"]


def test_transient_error_gives_up_after_max_retries(service, sleeps):
    FakeGraph.outcomes = [TimeoutError("t")] * 5
    result = service.analyze(req())
    assert result.status == "FAILED" and result.error.transient is True and result.rating is None
    assert len(FakeGraph.instances) == 3 and sleeps == [1.0, 2.0]


def test_permanent_error_fails_fast_and_hides_secrets(service, sleeps):
    FakeGraph.outcomes = [ValueError("Incorrect API key provided: sk-proj-abcdefghijklmnopqrstuv")]
    result = service.analyze(req())
    assert result.status == "FAILED" and result.error.transient is False and not sleeps
    assert result.error.type == "ValueError" and "Incorrect API key" in result.error.message
    assert "abcdefghijklmnopqrstuv" not in result.error.message
    assert service.get_result(result.analysis_id).status == "FAILED"   # failures are stored too


def test_report_save_problem_does_not_lose_the_analysis(service):
    FakeGraph.html = False
    result = service.analyze(req())
    assert result.status == "COMPLETED" and result.report_path is None
    assert any(w.startswith("REPORT_SAVE_FAILED") for w in result.warnings)


def test_request_validation():
    with pytest.raises(ValidationError):
        req(analysis_profile="WEEKLY")
    with pytest.raises(ValidationError):
        req(analysis_date=date.today() + timedelta(days=3))
    with pytest.raises(ValidationError):
        req(analysts=["market", "astrology"])
    with pytest.raises(ValidationError):
        req(symbol="BAD SYMBOL")
    assert req(symbol="reliance.ns", analysis_profile="swing").ticker == "RELIANCE.NS"


def test_batch_keeps_order_and_isolates_failures(service):
    FakeGraph.outcomes = [(good_state(), "Buy"), RuntimeError("model exploded"), (good_state(), "Hold")]
    batch = BatchAnalysisRequest(
        stocks=["RELIANCE", "BAD SYMBOL", StockInput(symbol="TCS", security_id="11536"), "INFY", "WIPRO"],
        analysis_profile="swing",
    )
    result = service.analyze_many(batch)
    assert (result.total, result.completed, result.failed, result.status) == (5, 3, 2, "PARTIAL")
    assert [r.base_symbol for r in result.results] == ["RELIANCE", "BAD SYMBOL", "TCS", "INFY", "WIPRO"]
    assert result.results[1].error.type == "InvalidRequest"
    assert result.results[2].security_id == "11536"
    # BAD SYMBOL never reaches the graph; TCS consumes the RuntimeError; INFY and WIPRO succeed
    assert [r.status for r in result.results] == ["COMPLETED", "FAILED", "FAILED", "COMPLETED", "COMPLETED"]
    assert [r.rating for r in result.results] == ["BUY", None, None, "HOLD", "BUY"]


def test_batch_accepts_module_1_candidates_directly(service):
    module1_response = {"status": "SUCCESS", "total_candidates": 2, "candidates": [
        {"symbol": "RELIANCE", "security_id": "2885", "exchange": "NSE"},
        {"symbol": "TCS", "security_id": "11536", "exchange": "BSE"}]}
    batch = BatchAnalysisRequest(stocks=module1_response["candidates"])
    result = service.analyze_many(batch)
    assert result.status == "SUCCESS"
    assert [(r.symbol, r.security_id) for r in result.results] == [("RELIANCE.NS", "2885"), ("TCS.BO", "11536")]


def test_batch_all_failed_status(service):
    result = service.analyze_many(BatchAnalysisRequest(stocks=["BAD SYMBOL"]))
    assert result.status == "FAILED" and result.failed == 1


def test_parallel_batch_keeps_input_order(settings, sleeps):
    from dataclasses import replace
    from modules.M2_tradingagents.service import TradingAgentsService

    service = TradingAgentsService(replace(settings, max_parallel=3), graph_factory=FakeGraph, sleep=sleeps.append)
    result = service.analyze_many(BatchAnalysisRequest(stocks=["AAA", "BBB", "CCC", "DDD"]))
    assert [r.base_symbol for r in result.results] == ["AAA", "BBB", "CCC", "DDD"]


def test_async_wrapper(service):
    result = asyncio.run(service.analyze_async(req()))
    assert result.status == "COMPLETED"


def test_importing_the_package_loads_no_llm_library():
    import subprocess, sys
    code = ("import sys; sys.path.insert(0, %r); import modules.M2_tradingagents as m; "
            "print(any(k.startswith(('langchain_openai','langgraph','tradingagents.graph')) for k in sys.modules))"
            % str(__import__('pathlib').Path(__file__).resolve().parents[3]))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"
