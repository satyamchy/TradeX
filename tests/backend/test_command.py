from types import SimpleNamespace
from uuid import uuid4
import pytest
from test_auth import fixture_wallet, authenticated, app, URL
from modules.M3_decision_engine.session import trading as service
from modules.M2_tradingagents.analysis import backtest as backtest_service
from schemas.m3_command_schema import Setup, Command
from modules.M2_tradingagents.analysis.market import Market
from models import trading as t


def command(desk, action, **data):
    state = service.snapshot(desk)
    return service.control(
        desk, Command(key=uuid4(), action=action, session_id=state and state["id"], **data)
    )


@pytest.fixture
def desk(tmp_path):
    return SimpleNamespace(paper=fixture_wallet(tmp_path / "desk.sqlite"), market=Market(None))


def pending(desk):
    for _ in range(30):
        service.cycle(desk)
        state = service.snapshot(desk)
        if state["pending"]:
            return state["pending"]
    raise AssertionError(state)


def test_lifecycle(desk):
    state = command(desk, "Start", config=Setup())
    buy = pending(desk)
    assert buy["side"] == "BUY" and float(buy["risk"]) <= 500
    assert float(buy["limit"]) * buy["quantity"] <= 25000
    position = command(desk, "Approve", approval=buy["approval"])["position"]
    assert position["journey_id"] == buy["journey_id"]
    with pytest.raises(ValueError):
        command(desk, "Approve", approval=buy["approval"])
    command(desk, "Emergency")
    loss = pending(desk)
    assert loss["side"] == "SELL" and float(loss["net"]) < 0
    final = command(desk, "Approve", approval=loss["approval"])
    assert not final["position"] and final["stats"]["closed"] == 1
    rows = service.journeys(desk, session=state["id"])["rows"]
    row = next(r for r in rows if r["journey_id"] == buy["journey_id"])
    assert len({r["journey_id"] for r in rows}) == len(rows) > 1
    assert len({r["stock_id"] for r in rows}) == 1
    assert len(row["order_ids"]) == 2 and row["pnl"] < 0
    report = service.sessions(desk, 0)["rows"][0]
    assert report["evaluation"]["winRate"] == "0.0%"
    assert report["stats"]["net"] == loss["net"]
    assert {e["stage"] for e in row["events"]} == {
        "Discovery",
        "Analysis",
        "Risk",
        "Approval",
        "Execution",
        "Monitoring",
        "Exit",
        "Feedback",
    }
    with desk.paper.transaction() as db:
        assert len(db.conn.execute(db.query(t.orders)).all()) == 2


def test_pause_and_wallet_policy(desk):
    command(desk, "Start", config=Setup(execution="Automatic", requireApproval=False))
    buy = pending(desk)
    command(desk, "Pause")
    with pytest.raises(ValueError):
        command(desk, "Approve", approval=buy["approval"])
    service.cycle(desk)
    assert not service.snapshot(desk)["position"]
    command(desk, "Resume")
    command(desk, "Stop")
    assert service.snapshot(desk)["status"] == "Stopped"


def test_costs_and_replay(desk):
    result = backtest_service.run(desk, Setup())
    assert result["trades"] and float(result["fees"]) > 0
    assert service.snapshot(desk) is None


def test_automatic_policy_never_bypasses_loss_gate(desk):
    with desk.paper.transaction() as db:
        wallet = db.wallet("DEMO")
        wallet["requireApproval"] = False
        db.save_wallet("DEMO", wallet)
    command(desk, "Start", config=Setup(execution="Automatic", requireApproval=False))
    for _ in range(30):
        service.cycle(desk)
        if service.snapshot(desk)["position"]:
            break
    assert service.snapshot(desk)["stats"]["bought"] == 1
    command(desk, "Emergency")
    sale = pending(desk)
    assert sale["side"] == "SELL" and float(sale["net"]) < 0
    assert command(desk, "Reject", approval=sale["approval"])["position"]


def test_http(tmp_path, monkeypatch):
    monkeypatch.setenv("TRADEX_LEDGER", str(tmp_path / "client.db"))
    with authenticated(app) as client:
        live = dict(key=str(uuid4()), action="Start", config=dict(mode="LIVE", watchlist=["TCS"]))
        assert client.post(URL + "command", json=live).status_code == 409
        assert client.post(URL + "command", json=dict(live, config={"capital": -1})).status_code == 422
        session = client.post(URL + "command", json=dict(live, config={})).json()
        assert session["config"]["mode"] == "PAPER"
        assert client.get(URL + "snapshot").json()["command"]["id"] == session["id"]
        assert client.get(URL + "journeys").status_code == 200
        assert client.get(URL + "command/sessions").json()["rows"][0]["id"] == session["id"]


def test_migration_and_repeated_upgrade(tmp_path):
    from config.init_db import migrate_accounts
    from sqlalchemy import create_engine, select
    from models.accounts import UserSettings

    engine = create_engine("sqlite:///" + (tmp_path / "old.db").as_posix())
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE users(id TEXT PRIMARY KEY,buying BOOLEAN)")
        conn.exec_driver_sql("INSERT INTO users VALUES ('a',0)")
        conn.exec_driver_sql(
            "CREATE TABLE user_broker_accounts(user_id TEXT,client TEXT,token TEXT,client_hash TEXT,token_hash TEXT)"
        )
        conn.exec_driver_sql("INSERT INTO user_broker_accounts VALUES ('a','cipher1','cipher2','x','y')")
        conn.exec_driver_sql("CREATE TABLE desk_preferences(user_id TEXT,name TEXT,state JSON)")
        conn.exec_driver_sql(
            """INSERT INTO desk_preferences VALUES ('a','providers','{"default":"Ollama"}'),('a','telegram','{"enabled":false}')"""
        )
    migrate_accounts(engine)
    with engine.begin() as conn:
        row = conn.execute(select(UserSettings.__table__)).one()
        assert not row.buying and row.token == "cipher2"
        assert row.preferences == {"telegram": {"enabled": False}}
        assert conn.scalar(select(t.providers.c.state)) == {"default": "Ollama"}
        conn.execute(t.runs.insert().values(id="run", user_id="a", status="COMPLETED", details={}))
        conn.execute(
            t.results.insert().values(
                user_id="a", scan_id="run", symbol="ABC", ordinal=1, metrics={"score": 27}
            )
        )
        conn.execute(UserSettings.__table__.update().values(buying=True))
    migrate_accounts(engine)
    migrate_accounts(engine)
    with engine.connect() as conn:
        assert conn.scalar(select(UserSettings.buying))
        assert conn.execute(select(t.stock_journeys)).one().score == 27
    engine.dispose()


def test_restart_and_rollback(desk):
    from models.journey import append
    from modules.M3_decision_engine.session.paper import PaperBroker

    command(desk, "Start", config=Setup())
    buy = pending(desk)
    ledger = desk.paper.ledger
    desk.paper = PaperBroker(ledger.engine, ledger.uid)
    assert service.snapshot(desk)["pending"] == buy
    with pytest.raises(RuntimeError), desk.paper.transaction() as db:
        append(db, buy["journey_id"], "Feedback", "Simulated rollback")
        raise RuntimeError()
    assert service.journeys(desk, search=buy["journey_id"])["rows"][0]["stage"] == "Approval"


def test_live_recovery_never_resubmits(desk, monkeypatch):
    from unittest.mock import Mock
    from modules.M3_decision_engine.session import live as live
    from modules.M3_decision_engine.session import execution as execution
    from models import trading_session as repo
    from models.journey import discovery
    from utils.nse_session import now_ist

    broker = desk.market.broker = Mock()
    broker.account.return_value = dict(
        status="Connected", verified=True, available=50000, Orders=[], Positions=[], Trades=[], Holdings=[]
    )
    broker.resolve.return_value = "123"
    setup = Setup(mode="LIVE", watchlist=["TCS"])
    with pytest.raises(ValueError):
        command(desk, "Start", config=setup, authorization=live.CONSENT)
    monkeypatch.setattr(live, "settings", SimpleNamespace(live_execution_allowed=True))
    monkeypatch.setenv("DHAN_LIVE_READY", "true")
    monkeypatch.setattr(live, "is_nse_cash_session_open", lambda: True)
    monkeypatch.setattr(live, "is_past_entry_cutoff", lambda: False)
    command(desk, "Start", config=setup, authorization=live.CONSENT)
    with desk.paper.transaction() as db:
        state = repo.current(db)
        row = discovery(db.uid, state["id"], "TCS", "Fixture")
        db.conn.execute(t.stock_journeys.insert().values(**row))
        state["bar"] = int(now_ist().timestamp()) - 310
        execution.submit(
            db,
            state,
            dict(
                symbol="TCS",
                journey_id=row["journey_id"],
                quantity=2,
                side="BUY",
                limit="100",
                risk="5",
                stop="98",
                target="104",
                distance="2",
            ),
            approved=True,
        )
        repo.save(db, state)
    broker.read.side_effect = TimeoutError
    for _ in range(2):
        with pytest.raises(TimeoutError):
            service.cycle(desk)
    assert broker.sdk.place_order.call_count == 1
    tag = broker.sdk.place_order.call_args.kwargs["tag"]
    broker.read.side_effect = None
    broker.read.return_value = dict(
        orderId="dhan1",
        correlationId=tag,
        transactionType="BUY",
        securityId="123",
        quantity=2,
        filledQty=2,
        averageTradedPrice=99,
        orderStatus="TRADED",
    )
    service.cycle(desk)
    assert service.snapshot(desk)["position"]["entry"] == "99"
    assert broker.sdk.place_order.call_count == 1


def test_daily_budget_includes_charges():
    from decimal import Decimal
    from modules.M3_decision_engine.session.sizing import size

    cfg = Setup().model_dump(mode="json")
    daily = dict(count=0, net="-1499.99")
    terms, reason = size(cfg, daily, dict(close=100), 1, True, Decimal("100000"))
    assert terms is None and reason
