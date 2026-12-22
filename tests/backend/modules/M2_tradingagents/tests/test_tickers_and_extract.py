import pytest

from modules.M2_tradingagents.errors import describe, is_transient, redact
from modules.M2_tradingagents.extract import build_research, map_rating
from modules.M2_tradingagents.tickers import base_symbol, to_yahoo_ticker

from .conftest import good_state


@pytest.mark.parametrize("symbol,exchange,expected", [
    ("RELIANCE", "NSE", "RELIANCE.NS"),
    ("tcs", "nse", "TCS.NS"),
    ("INFY", "BSE", "INFY.BO"),
    ("RELIANCE.NS", "NSE", "RELIANCE.NS"),
    ("M&M", "NSE", "M&M.NS"),
    ("BAJAJ-AUTO", "NSE", "BAJAJ-AUTO.NS"),
    ("AZN.L", "NSE", "AZN.L"),
])
def test_to_yahoo_ticker(symbol, exchange, expected):
    assert to_yahoo_ticker(symbol, exchange) == expected


@pytest.mark.parametrize("symbol,exchange", [("REL IANCE", "NSE"), ("", "NSE"), ("../etc", "NSE"), ("TCS", "NYSE")])
def test_to_yahoo_ticker_rejects_bad_input(symbol, exchange):
    with pytest.raises(ValueError):
        to_yahoo_ticker(symbol, exchange)


def test_base_symbol():
    assert base_symbol("RELIANCE.NS") == "RELIANCE"
    assert base_symbol("RELIANCE") == "RELIANCE"


@pytest.mark.parametrize("raw,expected", [
    ("Buy", "BUY"), ("Overweight", "BUY"), (" hold ", "HOLD"),
    ("Underweight", "SELL"), ("SELL", "SELL"), ("REVIEW", "REVIEW"), (None, "REVIEW"), ("moon", "REVIEW"),
])
def test_map_rating(raw, expected):
    assert map_rating(raw) == expected


def test_research_uses_real_bull_bear_and_risk_text_without_duplication():
    research = build_research(good_state())
    assert research.technical_report == "RSI 61, price above 50DMA."
    assert research.fundamental_report == "Healthy balance sheet."
    assert "Bull: strong momentum." in research.bull_bear_analysis
    assert "Bear: stretched valuation." in research.bull_bear_analysis
    assert "Manager: go long." in research.bull_bear_analysis
    # the combined `history` field must not be appended again
    for line in ("Aggressive: size up.", "Conservative: tight stop.", "Neutral: half size."):
        assert research.risk_assessment.count(line) == 1
    assert research.trader_plan == "Trader: buy on dip."


def test_research_is_none_for_analysts_that_did_not_run():
    state = good_state() | {"fundamentals_report": "", "sentiment_report": "  "}
    research = build_research(state)
    assert research.fundamental_report is None and research.sentiment_report is None


def test_reports_are_redacted():
    state = good_state() | {"news_report": "token api_key=sk-abcdefghijklmnop1234 leaked"}
    assert "abcdefghijklmnop1234" not in build_research(state).news_report


class _Status(Exception):
    def __init__(self, status):
        super().__init__("x")
        self.status_code = status


class RateLimitError(Exception):
    pass


@pytest.mark.parametrize("exc,expected", [
    (_Status(429), True), (_Status(503), True), (_Status(401), False), (_Status(400), False),
    (RateLimitError("slow down"), True), (TimeoutError(), True), (ConnectionError(), True),
    (ValueError("OPENAI_API_KEY not set"), False), (RuntimeError("boom"), False),
])
def test_is_transient(exc, expected):
    assert is_transient(exc) is expected


def test_is_transient_follows_the_cause_chain():
    try:
        try:
            raise _Status(502)
        except Exception as inner:
            raise RuntimeError("wrapped") from inner
    except RuntimeError as outer:
        assert is_transient(outer)


def test_describe_redacts_secrets_and_truncates():
    text = describe(RuntimeError("bad key sk-proj-abcdefghijklmnop and Bearer abc.def.ghi " + "x" * 900))
    assert "abcdefghijklmnop" not in text and "abc.def.ghi" not in text and len(text) <= 500
    assert redact("gsk_abcdefghijklmnopqrstuv") == "[REDACTED]"
