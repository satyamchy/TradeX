import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from modules.M2_tradingagents.analysis.market import Market
from modules.M3_decision_engine.session import autopilot as agent
from modules.M3_decision_engine.session import trading
from schemas.m3_command_schema import Setup
from test_auth import fixture_wallet
from test_command import command
from utils.nse_session import IST

NOW = datetime(2026, 5, 4, 9, 20, 10, tzinfo=IST)
CAL = {"2026-01-26"}


@pytest.fixture
def desk(tmp_path):
    return SimpleNamespace(paper=fixture_wallet(tmp_path / "agent.sqlite"), market=Market(None))


@pytest.fixture
def scheduled(desk, monkeypatch):
    monkeypatch.setattr(agent, "now_ist", lambda: NOW)
    monkeypatch.setattr(trading, "now_ist", lambda: NOW)
    monkeypatch.setattr(trading, "is_nse_cash_session_open", lambda: True)
    desk.stop_agent = asyncio.Event()
    desk.auth = SimpleNamespace(status=lambda: {"status": "Active"})
    command(desk, "Autopilot", config=Setup(watchlist=["INFY"], execution="Automatic"))
    return desk


def test_no_live_or_synthetic(desk):
    for cfg in [Setup(), Setup(watchlist=["INFY"], mode="LIVE", execution="Automatic")]:
        with pytest.raises(ValueError, match="Automatic PAPER"):
            command(desk, "Autopilot", config=cfg)
    command(desk, "Start", config=Setup())
    assert not agent.prepare(desk, CAL, NOW)


def test_schedule_and_controls(scheduled):
    d = scheduled
    assert agent.prepare(d, CAL, NOW.replace(minute=15))["autopilot"]["status"] == "Scanning"
    for now, calendar in [
        (NOW, set()),
        (NOW, {str(NOW.date())}),
        (NOW.replace(hour=15), CAL),
        (NOW - timedelta(days=1), CAL),
    ]:
        assert not agent.prepare(d, calendar, now)
    d.auth = None
    assert agent.prepare(d, CAL, NOW)
    assert "Reconnect" in trading.snapshot(d)["autopilot"]["notice"]
    with pytest.raises(ValueError, match="automatically"):
        trading.cycle(d)
    command(d, "Pause")
    assert not agent.prepare(d, CAL, NOW)
    command(d, "Resume")
    command(d, "Emergency")
    assert not agent.prepare(d, CAL, NOW)


def test_late_response_cannot_trade(scheduled, monkeypatch):
    d = scheduled
    old = agent.prepare(d, CAL, NOW)
    assert old["autopilot"]["status"] == "Scanning"
    monkeypatch.setattr(
        agent.factors, "load", Mock(return_value={"INFY": [{"time": NOW.timestamp() - 310}]})
    )
    command(d, "Stop")
    agent.execute(d, old)
    assert trading.snapshot(d)["bar"] == 0


def test_data_checks_dedup_and_report(scheduled, monkeypatch):
    d = scheduled
    bars = [
        {
            "time": int(NOW.timestamp()) - 610,
            "open": 100,
            "high": 101,
            "low": 99,
            "close": 100,
            "volume": 1200,
            "fast": 100,
            "slow": 99,
        }
    ]
    data = {"symbol": "INFY", "source": "Synthetic replay", "bars": bars}
    monkeypatch.setattr(d.market, "load", lambda q: data)
    for source in ["Synthetic replay", "Dhan"]:
        data["source"] = source
        agent.execute(d, agent.prepare(d, CAL, NOW))
        assert trading.snapshot(d)["autopilot"]["status"] == "Blocked"
    bars[0]["time"] += 300
    monkeypatch.setattr(agent.factors, "breadth", lambda u: 1)
    evaluate = Mock(
        return_value={
            "decision": "WAIT",
            "reason": "Test",
            "score": 0,
            "points": {},
            "response": {},
            "terms": None,
        }
    )
    monkeypatch.setattr(trading.analysis_service, "evaluate", evaluate)
    old = agent.prepare(d, CAL, NOW)
    agent.execute(d, old)
    agent.execute(d, old)
    evaluate.assert_called_once()
    assert not agent.prepare(d, CAL, NOW)
    for _ in range(2):
        assert not agent.prepare(d, CAL, NOW.replace(hour=15, minute=45))
    assert trading.snapshot(d)["autopilot"]["report"]["entries"] == 0
    from utils.nse_session import now_ist
    d.paper.ledger.cache.clear()
    with d.paper.transaction() as db:
        logs = agent.repo.audit_day(db, now_ist().date())["events"]
        assert not agent.repo.audit_day(db, now_ist().date() - timedelta(days=1))["events"]
    assert sum(item["stage"] == "Summary" for item in logs) == 1
    choices = [item for item in logs if item["stage"] == "Selection"]
    assert len(choices) == 1
    assert choices[0]["reason"] == "Test" and choices[0]["decision"] == "WAIT"
    assert choices[0]["symbol"] == "INFY" and choices[0]["threshold"] == 60
    assert all(item["reason"] for item in logs)


def test_paper_calendar_fallback():
    assert agent.paper_calendar(set(), 2026, 12) == {"2026-12-25"}
    assert not agent.paper_calendar(set(), 2026, 11)
    dates = agent.paper_calendar(set(), 2027)
    assert "2027-01-01" not in dates and "2027-01-26" in dates and len(dates) == 10
    assert not agent.paper_calendar(set(), 2028)
    assert agent.paper_calendar({"2027-01-01"}, 2027) == {"2027-01-01"}


def test_denied_history_identifies_stage_without_provider_body(scheduled, monkeypatch):
    from utils.nse_session import now_ist

    d = scheduled
    monkeypatch.setattr(d.market, "load", Mock(side_effect=PermissionError("sensitive fixture")))
    assert agent.execute(d, agent.prepare(d, CAL, NOW)) == "retry"
    with d.paper.transaction() as db:
        rows = agent.repo.audit_day(db, now_ist().date())["events"]
    assert "sensitive fixture" not in str(rows)
    failure = next(r for r in rows if r["stage"] == "Candle error")
    assert (failure["symbol"], failure["minutes"], failure["provider"]) == ("INFY", 5, "Dhan")
    assert "Data API" in failure["reason"]
    assert not trading.snapshot(d)["orders"]


def test_january_first_2027_schedule(scheduled, monkeypatch):
    d = scheduled
    day = datetime(2027, 1, 1, 8, 45, tzinfo=IST)
    holidays = agent.paper_calendar(set(), 2027)
    assert not agent.prepare(d, None, day)
    assert agent.prepare(d, None, day.replace(hour=9, minute=0)) == "calendar"
    opening = day.replace(hour=9, minute=15)
    assert not agent.prepare(d, CAL, opening)
    assert "calendar unavailable" in trading.snapshot(d)["autopilot"]["detail"]
    monkeypatch.setattr(agent, "now_ist", lambda: opening)
    monkeypatch.setattr(d.market, "load", lambda q: {
        "symbol": "INFY", "source": "Dhan", "bars": [{"time": int(opening.timestamp())-65000}]
    })
    agent.execute(d, agent.prepare(d, holidays, opening))
    assert not agent.prepare(d, holidays, opening + timedelta(minutes=4))
    assert trading.snapshot(d)["bar"] == 0
    assert agent.prepare(d, holidays, opening + timedelta(minutes=5))["autopilot"]["status"] == "Scanning"
    assert not agent.prepare(d, holidays, day.replace(hour=14, minute=45))
    assert not agent.prepare(d, holidays, day.replace(hour=15, minute=45))
    assert trading.snapshot(d)["autopilot"]["report"]["day"] == "2027-01-01"
    assert not agent.prepare(d, holidays, opening + timedelta(days=1))
    assert not agent.prepare(d, holidays, opening.replace(day=26))


@pytest.mark.parametrize("fallback", [False, True])
def test_restart_preserves_position_and_guardian(scheduled, monkeypatch, fallback):
    d = scheduled
    bars = [
        {
            "time": int(NOW.timestamp()) - 310,
            "open": 100,
            "high": 101,
            "low": 99,
            "close": 100,
            "previousClose": 99,
            "volume": 1200,
            "fast": 100,
            "slow": 99,
        }
    ]
    def market(q):
        if fallback and q.source == "DHAN":
            raise PermissionError("denied")
        return {"symbol": "INFY", "source": "Yahoo Finance" if fallback else "Dhan",
                "provider": q.source, "bars": bars}
    monkeypatch.setattr(d.market, "load", market)
    terms = {"quantity": 10, "limit": "100", "stop": "98", "target": "104", "distance": "2", "risk": "20"}
    monkeypatch.setattr(
        trading.analysis_service,
        "evaluate",
        lambda *args: {
            "decision": "BUY",
            "reason": "Fixture",
            "score": 90,
            "points": {},
            "response": {},
            "terms": terms,
        },
    )
    agent.execute(d, agent.prepare(d, CAL, NOW))
    pending = trading.snapshot(d)["pending"]
    assert pending["side"] == "BUY"
    if fallback:
        assert trading.snapshot(d)["autopilot"]["source"] == "Yahoo Finance"
        d.auth = None
    else:
        d.auth.blocked = True
        with pytest.raises(ValueError, match="Reconnect"):
            command(d, "Approve", approval=pending["approval"])
        d.auth.blocked = False
    command(d, "Approve", approval=pending["approval"])
    d.paper.ledger.cache.clear()
    assert trading.snapshot(d)["position"]["quantity"] == 10
    command(d, "Stop")
    later = NOW + timedelta(minutes=5)
    monkeypatch.setattr(agent, "now_ist", lambda: later)
    monkeypatch.setattr(trading, "now_ist", lambda: later)
    bars[0].update(time=int(later.timestamp()) - 310, close=110, high=111)
    agent.execute(d, agent.prepare(d, CAL, later))
    state = trading.snapshot(d)
    assert state["position"] is None
    assert state["stats"]["closed"] == 1
    assert state["autopilot"]["status"] == "Stopped"


def test_entitlement_denial_switches_entire_batch_and_cools_down(scheduled, monkeypatch):
    desk = scheduled
    calls = []
    desk.auth.maintain = Mock()
    def load(q):
        calls.append((q.source, q.symbol))
        if q.source == "DHAN" and q.symbol == "TCS":
            raise PermissionError("denied")
        return {"source": "Dhan" if q.source == "DHAN" else "Yahoo Finance - delayed",
                "symbol": q.symbol, "provider": q.source, "bars": [{"time": NOW.timestamp()-310}]}

    monkeypatch.setattr(desk.market, "load", load)
    state = trading.snapshot(desk)
    cfg = dict(state["config"], watchlist=["INFY", "TCS"])
    data, name, errors, notice, cooldown = agent.paper_history(desk, state, cfg)
    assert set(data) == {"INFY", "TCS"} and name == "Yahoo Finance"
    assert errors[0][1] == "TCS" and "Data API" in notice
    assert calls[-2:] == [("YAHOO_FINANCE", "INFY"), ("YAHOO_FINANCE", "TCS")]
    desk.auth.maintain.assert_not_called()
    state["autopilot"]["dhanRetry"] = cooldown
    calls.clear()
    agent.paper_history(desk, state, cfg)
    assert len(calls) == 2 and all(c[0] == "YAHOO_FINANCE" for c in calls)
    state["config"]["mode"] = "LIVE"
    with pytest.raises(ValueError):
        agent.paper_history(desk, state, cfg)


def test_missing_token_and_stale_yahoo_block_entries(scheduled, monkeypatch):
    d = scheduled
    d.auth = None
    load = Mock(return_value={"source": "Yahoo Finance", "provider": "YAHOO_FINANCE",
                              "symbol": "INFY", "bars": [{"time": NOW.timestamp()-610}]})
    monkeypatch.setattr(d.market, "load", load)
    assert agent.execute(d, agent.prepare(d, CAL, NOW)) == "retry"
    assert load.call_args.args[0].source == "YAHOO_FINANCE"
    state = trading.snapshot(d)
    assert not state["orders"] and state["autopilot"]["dataFailure"]


def test_ai_chain_invalid_quota_then_success(monkeypatch):
    import httpx
    from modules.M2_tradingagents.analysis import paper_advice as advice

    for n in ("GROQ_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.setenv(n, "fixture")
    response = httpx.Response(429, request=httpx.Request("POST", "https://example.invalid"))
    generate = Mock(side_effect=[{"report": "invalid"},
                                 httpx.HTTPStatusError("quota", request=response.request, response=response),
                                 {"report": '[{"symbol":"INFY","trend":"UP"}]'}])
    monkeypatch.setattr(advice.research, "generate", generate)
    args = ({"INFY": [{"close": 12}]}, "Yahoo Finance", {})
    assert advice.review(*args, False, lambda: True) == ("Local technical", {}, [])
    name, result, attempts = advice.review(*args, True, lambda: True)
    assert name == "OpenAI" and result == {"INFY": "UP"}
    assert [n for n, _ in attempts] == ["Groq", "Gemini", "OpenAI"]
    assert attempts[1][1] == "HTTP 429"
    assert "fixture" not in str(attempts)
    with pytest.raises(ValueError):
        advice.validate('[{"symbol":"INFY","trend":"BUY"}]', {"INFY"})
