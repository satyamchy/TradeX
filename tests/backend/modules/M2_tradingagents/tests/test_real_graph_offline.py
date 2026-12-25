"""Runs the REAL vendored TradingAgents LangGraph pipeline with a scripted fake LLM and
stubbed market data (no network, no cost). Proves the adapter works against the true
final-state shape, not only against hand-written fakes."""

from datetime import date

import pandas as pd
import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from modules.M2_tradingagents.schemas import AnalysisRequest
from modules.M2_tradingagents.service import TradingAgentsService

from tradingagents.agents import context
from tradingagents.agents.analysts import sentiment_analyst
from tradingagents.dataflows import router
from tradingagents.dataflows.vendors.yahoo import market as yahoo_market, snapshot
from tradingagents.graph import trading_graph

TRADE_DATE = "2026-01-09"
TEXT = "Report body.\n\n**Rating**: Overweight\n\nFINAL TRANSACTION PROPOSAL: **BUY**"
ARGS = {"symbol": "RELIANCE.NS", "ticker": "RELIANCE.NS", "curr_date": TRADE_DATE, "start_date": "2026-01-02",
        "end_date": TRADE_DATE, "indicator": "rsi", "topic": "RBI rate cut", "freq": "quarterly"}


class ScriptedModel(BaseChatModel):
    """Calls every bound tool once, then answers with TEXT."""

    tools: tuple = ()
    seen: list = Field(default_factory=list)   # every prompt the agents sent (shared across bound copies)

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self.model_copy(update={"tools": tuple(tools)})

    def with_structured_output(self, schema, **kwargs):
        raise NotImplementedError  # forces the free-text path, like a model without structured output

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:  # noqa: V107 - framework parameter
        self.seen.append("\n".join(str(m.content) for m in messages))
        if self.tools and not isinstance(messages[-1], ToolMessage):
            calls = [{"name": t.name, "id": f"call_{i}",
                      "args": {k: v for k, v in ARGS.items() if k in t.tool_call_schema.model_json_schema()["properties"]}}
                     for i, t in enumerate(self.tools)]
            message = AIMessage(content="", tool_calls=calls)
        else:
            message = AIMessage(content=TEXT)
        return ChatResult(generations=[ChatGeneration(message=message)])


class _Client:
    def __init__(self, model):
        self.model = model

    def get_llm(self):
        return self.model


@pytest.fixture
def offline(monkeypatch):
    for method, vendors in router.VENDOR_METHODS.items():
        for vendor in vendors:
            monkeypatch.setitem(vendors, vendor, lambda *a, _m=method, **k: f"{_m} data")
    prices = pd.DataFrame({"Date": pd.bdate_range(end=TRADE_DATE, periods=60), "Open": 100.0, "High": 101.0,
                           "Low": 99.0, "Close": 100.5, "Volume": 1_000_000})
    monkeypatch.setattr(snapshot, "load_ohlcv", lambda *a, **k: prices.copy())
    monkeypatch.setattr(sentiment_analyst, "fetch_stocktwits_messages", lambda *a, **k: "no posts")
    monkeypatch.setattr(sentiment_analyst, "fetch_reddit_posts", lambda *a, **k: "no posts")
    monkeypatch.setattr(yahoo_market.yf, "Ticker", lambda s: type("T", (), {"info": {"longName": "Reliance"}})())
    model = ScriptedModel()
    monkeypatch.setattr(trading_graph, "create_tier_client", lambda config, tier, **k: _Client(model))
    context._identity.cache_clear()
    return model


def run(settings, profile):
    service = TradingAgentsService(settings)   # default factory = the real vendored TradingAgentsGraph
    request = AnalysisRequest(symbol="RELIANCE", analysis_profile=profile, analysis_date=date.fromisoformat(TRADE_DATE))
    return service, service.analyze(request)


def test_intraday_profile_runs_the_real_graph(offline, settings):
    service, result = run(settings, "INTRADAY")

    assert result.status == "COMPLETED", result.error
    assert (result.rating, result.source_rating, result.symbol) == ("BUY", "Overweight", "RELIANCE.NS")
    r = result.research
    assert r.technical_report and r.news_report and r.sentiment_report
    assert r.fundamental_report is None                      # INTRADAY does not run the fundamentals analyst
    assert "## Bull Researcher" in r.bull_bear_analysis and "## Bear Researcher" in r.bull_bear_analysis
    assert "## Research Manager Verdict" in r.bull_bear_analysis
    for title in ("Aggressive", "Conservative", "Neutral"):
        assert f"## {title} Analyst" in r.risk_assessment
    assert r.trader_plan and result.final_decision
    assert (settings.data_dir / result.report_path).read_text(encoding="utf-8").lstrip().startswith("<")
    assert (settings.data_dir / "memory" / "trading_memory.md").is_file()   # TradingAgents memory stays in M2 data dir
    assert service.get_result(result.analysis_id) == result


def test_swing_profile_adds_fundamentals(offline, settings):
    _, result = run(settings, "SWING")
    assert result.status == "COMPLETED", result.error
    assert result.research.fundamental_report
    assert result.analysts == ["market", "social", "news", "fundamentals"]
