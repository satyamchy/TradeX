"""Shared fixtures. Tests make NO network calls and cost nothing."""

import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[3]  # .../backend
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from modules.M2_tradingagents.service import TradingAgentsService  # noqa: E402  (also adds ./vendor to sys.path)
from modules.M2_tradingagents.settings import M2Settings  # noqa: E402


class FakeGraph:
    """Stands in for TradingAgentsGraph. Behaviour is scripted per test through class attributes."""

    instances: list = []
    outcomes: list = []          # each item: an Exception to raise, or (state, rating) to return
    html: bool = True

    def __init__(self, selected_analysts, debug, config, knowledge_block=None):
        self.selected_analysts = selected_analysts
        self.config = config
        self.knowledge_block = knowledge_block
        FakeGraph.instances.append(self)

    def propagate(self, ticker, trade_date):
        self.ticker, self.trade_date = ticker, trade_date
        outcome = FakeGraph.outcomes.pop(0) if FakeGraph.outcomes else (good_state(), "Buy")
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    def save_reports(self, state, ticker, save_path=None, html=True):
        if FakeGraph.html:
            (Path(save_path) / "complete_report.html").write_text("<html></html>", encoding="utf-8")
        return Path(save_path) / "complete_report.md"


def good_state() -> dict:
    return {
        "market_report": "RSI 61, price above 50DMA.",
        "fundamentals_report": "Healthy balance sheet.",
        "news_report": "Positive news flow.",
        "sentiment_report": "Bullish chatter.",
        "investment_debate_state": {
            "bull_history": "Bull: strong momentum.",
            "bear_history": "Bear: stretched valuation.",
            "history": "Bull: strong momentum.\nBear: stretched valuation.",
        },
        "investment_plan": "Manager: go long.",
        "trader_investment_plan": "Trader: buy on dip.",
        "risk_debate_state": {
            "aggressive_history": "Aggressive: size up.",
            "conservative_history": "Conservative: tight stop.",
            "neutral_history": "Neutral: half size.",
            "history": "Aggressive: size up.\nConservative: tight stop.\nNeutral: half size.",
        },
        "final_trade_decision": "**Rating**: Buy\nFinal call.",
        "memory_note": "",
    }


@pytest.fixture(autouse=True)
def reset_fake_graph():
    FakeGraph.instances, FakeGraph.outcomes, FakeGraph.html = [], [], True
    yield


@pytest.fixture
def settings(tmp_path):
    return M2Settings(data_dir=tmp_path / "m2", llm_provider="openai", quick_model="q-model",
                      deep_model="d-model", max_retries=2, retry_backoff_seconds=1.0)


@pytest.fixture
def sleeps():
    return []


@pytest.fixture
def service(settings, sleeps):
    return TradingAgentsService(settings, graph_factory=FakeGraph, sleep=sleeps.append)
