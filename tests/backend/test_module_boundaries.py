"""Offline module contracts, executed in the regression runner's isolated backend."""
import asyncio
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from schemas.common_schema import DecisionStatus, ExecutionMode
from modules.M5_position_monitoring.exits import InvalidExitCandidate, PositionExitWorkflow
from modules.M6_activity import tracking


def test_broker_and_reporting_boundaries():
    from modules.M4_execution.gateways.desk_broker import DhanBroker
    from modules.M4_execution.gateways.dhan_service import DhanAPI
    from modules.M4_execution.gateways.dhan_auth import Account

    for adapter in (DhanBroker, DhanAPI, Account):
        assert adapter.__module__.startswith("modules.M4_execution.")
    for root in ("controllers", "routes", "modules"):
        for path in Path(root).rglob("*.py"):
            if {"vendor", "tests", "M4_execution"}.intersection(path.parts):
                continue
            source = path.read_text(encoding="utf8")
            assert "from dhanhq import" not in source and ".sdk.place_order(" not in source, path
            if "M6_activity" in path.parts:
                assert "modules.M2_tradingagents.analysis.strategy" not in source, path


@pytest.mark.parametrize("mark,fill", [("95","105"), ("105","95"), ("100","100")])
def test_legacy_exit_requires_positive_net_without_a_grant(mark, fill):
    candidate = SimpleNamespace(action="EXIT_CANDIDATE", position_id=uuid4(), trigger_id=uuid4(),
                                exit_quantity=1, trigger_reason="STOP_LOSS", symbol="ABC",
                                current_price=Decimal(mark))
    intent = SimpleNamespace(reference_price=Decimal(fill), quantity=1)
    decisions = AsyncMock()
    decisions.evaluate_exit.return_value = SimpleNamespace(
        status=DecisionStatus.SELL_APPROVED, order_intent=intent)
    executions = AsyncMock()
    with pytest.raises(InvalidExitCandidate, match="approval"):
        asyncio.run(PositionExitWorkflow(decisions, executions).process_exit_candidate(
            candidate, owner_id=7, security_id="123", confirmed_open_quantity=1,
            average_price=Decimal("100"), strategy_key="test", strategy_version="1",
            mode=ExecutionMode.PAPER))
    executions.execute_decision.assert_not_awaited()


def test_observer_failure_never_repeats_or_masks_submission(monkeypatch):
    monkeypatch.setattr(tracking, "active", lambda: True)
    monkeypatch.setattr(tracking, "emit", Mock(side_effect=RuntimeError("sink unavailable")))
    submit = Mock(side_effect=["sent", TimeoutError("unknown")])

    @tracking.observed("M4", "broker_submit")
    def send(service):
        return submit()

    assert send(None) == "sent"
    submit.assert_called_once()
    with pytest.raises(TimeoutError, match="unknown"):
        send(None)
    assert submit.call_count == 2


def test_guardian_uses_completed_daily_sessions_for_advice_only():
    from datetime import datetime
    from utils.nse_session import IST
    from modules.M5_position_monitoring.guardian import evidence as tools
    from modules.M5_position_monitoring.guardian.agent import PositionGuardianAgent

    observed = datetime(2026, 1, 12, 12, tzinfo=IST)
    row = dict(symbol="ABC", exchange="NSE_EQ", average="100", price="98",
               available=2, observed=observed.isoformat(), settings={"reason": "test"})
    market = Mock()
    market.load.side_effect = [
        {"bars": [dict(time=observed.timestamp()-300, fast=101, slow=100, rsi=35)] * 21},
        {"bars": [{"close": 1}] + [{"close": 105}] * 200},
    ]
    evidence = tools.evidence(row, market)
    daily = market.load.call_args.args[0]
    assert daily.minutes == 1440 and daily.end < observed.date()
    assert evidence.indicators["sma200"] == 105
    result = PositionGuardianAgent(SimpleNamespace(model="")).run(evidence)
    assert result["action"] == "SELL"
    assert result["recommendation"] == "EXIT_RECOMMENDED"


def test_modular_activity_routes_use_controller_and_scope_reports():
    import sqlite3
    from routes.route_activity import router
    from models import activity_report as reports

    assert len(router.routes) == 7
    assert all(route.endpoint.__module__ == "controllers.activity_controller" for route in router.routes)
    with sqlite3.connect(":memory:") as db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE activity(owner, module, action, duration_ms)")
        db.executemany("INSERT INTO activity VALUES (?, 'M5', 'monitor', ?)", [(7, 10), (8, 20)])
        assert reports.durations(db, 7, {}, None)[0]["mean_ms"] == 10


def test_m4_rejects_uncommitted_or_unauthorized_ioc(monkeypatch):
    from modules.M4_execution.gateways.desk_broker import submit_ioc, now_ist

    broker = Mock()
    monkeypatch.setenv("DHAN_LIVE_READY", "true")
    with pytest.raises(PermissionError):
        submit_ioc(broker, {"sent": True}, authorized=None, live_enabled=False)
    with pytest.raises(ValueError):
        submit_ioc(broker, {}, authorized=str(now_ist().date()), live_enabled=True)
    broker.sdk.place_order.assert_not_called()


def test_generic_sdk_dispatch_cannot_bypass_write_authorization(monkeypatch):
    from modules.M4_execution.gateways import dhan_gateway

    sdk = Mock()
    monkeypatch.setattr(dhan_gateway, "dhanhq", sdk)
    monkeypatch.setenv("DHAN_LIVE_READY", "false")
    for method in ("modify_order", "place_order", "cancel_order", "unknown"):
        with pytest.raises(dhan_gateway.DhanRequestError):
            asyncio.run(dhan_gateway._sdk_call(method))
    sdk.assert_not_called()


def test_desk_audit_is_best_effort_after_commit():
    from time import perf_counter
    from modules.M6_activity.workspace import record_request

    desk = Mock()
    desk.paper.record.side_effect = OSError("disk full")
    record_request(desk, "/api/v1/paper", 200, perf_counter())
    desk.paper.record.assert_called_once()
    desk.paper.process.assert_not_called()
