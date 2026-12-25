"""No real SDK sessions, order submissions, broker calls or Yahoo network access."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Event
from unittest.mock import Mock, patch
import base64
import json
import os
import pytest
import pandas as pd

from modules.M4_execution.gateways.dhan_service import DhanAPI, Denied, SingleFlight, operations, search
from modules.M4_execution.gateways.dhan_auth import Account, expiry, totp
from modules.M2_tradingagents.analysis.history import History, normalize, ticker, yahoo
from modules.M4_execution.gateways.dhan_service import CANDLE_DENIED, check
from utils.nse_session import IST
from models.accounts import UserSettings
from test_auth import app, authenticated, URL

NOW = datetime(2026, 5, 4, 13, 0, tzinfo=IST)
START = NOW.date()
END = START + timedelta(days=1)
STAMP = int(NOW.replace(hour=9, minute=15).timestamp())


def candle(i=0):
    return dict(time=STAMP+i*300,open=10,high=11,low=9,close=10.5,volume=20)


def token(end):
    part = base64.urlsafe_b64encode(json.dumps({"exp":int(end.timestamp())}).encode())
    return "example." + part.decode().rstrip("=") + ".fixture"


def test_registry_and_gated_transport():
    assert len(operations) == 71
    assert "getQuote" in search("POST marketfeed")
    send = Mock()
    send.return_value.status_code = 200
    send.return_value.json.return_value = {"data":{"NSE_EQ":{"1":{"last_price":10}}}}
    api = DhanAPI(lambda:("fake-id","fake-token"),send)
    result = api.read("getLTP",body={"NSE_EQ":[1]})
    result.clear()
    assert api.read("getLTP",body={"NSE_EQ":[1]})["data"]
    send.assert_called_once()
    assert send.call_args.args == ("POST","https://api.dhan.co/v2/marketfeed/ltp")
    assert send.call_args.kwargs["headers"]["client-id"] == "fake-id"
    with pytest.raises(BlockingIOError):
        api.read("getLTP",body={"NSE_EQ":[1]},refresh=True)
    for op in ("renewToken","generateTpin","exitAllPositions","placeOrder","modifyOrder","cancelOrder"):
        with pytest.raises(PermissionError):
            api.read(op)
    with pytest.raises(ValueError):
        api.read("getIntradayHistorical",body={})
    send.assert_called_once()


@pytest.mark.parametrize("code",["DH-901","DH-902",806,807,808,809,810])
def test_access_errors(code):
    with pytest.raises(Denied):
        check({"status":"failure","errorCode":code})


@patch("modules.M2_tradingagents.analysis.history.now_ist",return_value=NOW)
@patch("modules.M2_tradingagents.analysis.history.Yahoo.fetch",return_value={"TEST":[candle()]})
def test_fallback_and_strict_mode(fetch,clock):
    broker=Mock()
    broker.history.side_effect = RuntimeError(CANDLE_DENIED)
    history=History(broker)
    args=("TEST",START,END,5)
    auto=history.read(*args)
    assert auto["provider"]=="YAHOO_FINANCE" and auto["fallback"]==CANDLE_DENIED
    assert history.read(*args)==auto
    broker.history.assert_called_once()
    fetch.assert_called_once()
    with pytest.raises(PermissionError,match="Dhan candle read denied"):
        history.read(*args,mode="DHAN")
    assert fetch.call_count==1
    history.read(*args,mode="YAHOO_FINANCE")
    assert broker.history.call_count==2
    broker.history.side_effect=BlockingIOError()
    with pytest.raises(BlockingIOError):
        history.read(*args,refresh=True)
    assert fetch.call_count==2
    broker.history.side_effect=None
    broker.history.return_value={("timestamp" if k=="time" else k):[v] for k,v in candle().items()}
    assert history.read(*args,refresh=True)["provider"]=="DHAN"
    assert history.read(*args)["provider"]=="DHAN"


def test_singleflight_refresh_and_failure():
    service=SingleFlight()
    started,finish=Event(),Event()
    def load():
        started.set()
        assert finish.wait(5)
        return {"bars":[1]}
    task=Mock(side_effect=load)
    with ThreadPoolExecutor(2) as pool:
        first=pool.submit(service.read,"same",task,refresh=True)
        assert started.wait(3)
        second=pool.submit(service.read,"same",task)
        finish.set()
        assert first.result()==second.result()
    task.assert_called_once()
    with pytest.raises(RuntimeError):
        service.read("same",Mock(side_effect=RuntimeError),refresh=True)
    assert service.read("same",task)=={"bars":[1]}
    task.assert_called_once()


def test_yahoo_mapping_timezones_and_missing_rows():
    assert ticker("XYZ","NSE")=="XYZ.NS"
    assert ticker("ABC.BO","BSE")=="ABC.BO"
    with pytest.raises(ValueError):
        ticker("XYZ.NS","BSE")
    frame=pd.DataFrame([[10,11,9,10.5,20]],index=pd.to_datetime([STAMP],unit="s",utc=True),
        columns=pd.MultiIndex.from_product([["Open","High","Low","Close","Volume"],["XYZ.BO"]]))
    with patch("yfinance.download",return_value=frame) as download, patch("modules.M2_tradingagents.analysis.history.now_ist",return_value=NOW):
        assert yahoo(["XYZ"],5,START,END,"BSE")["XYZ"]==[candle()]
        assert download.call_args.kwargs["auto_adjust"] is False
        with pytest.raises(ValueError):
            yahoo(["XYZ"],5,START-timedelta(days=90),END)
        download.assert_called_once()
    bars=[candle(i) for i in range(5)]
    assert normalize(bars,START,END,25,5,NOW)[0]["volume"]==100
    with pytest.raises(ValueError):
        normalize(bars[:2]+bars[3:],START,END,25,5,NOW)
    with pytest.raises(ValueError):
        normalize([bars[0],dict(bars[0],close=11)],START,END,5,5,NOW)


def test_manual_start_and_explicit_refresh(tmp_path,monkeypatch):
    monkeypatch.setenv("TRADEX_LEDGER",str(tmp_path/"desk.db"))
    with patch("modules.M4_execution.gateways.desk_broker.DhanBroker.account",return_value={"status":"Offline"}) as books, \
            patch("modules.M4_execution.gateways.desk_broker.DhanBroker.history") as candles, authenticated(app) as c:
        c.get(URL+"snapshot").raise_for_status()
        c.get(URL+"health").raise_for_status()
        books.assert_not_called()
        candles.assert_not_called()
        c.post(URL+"broker/refresh",json={}).raise_for_status()
        books.assert_called_once()
        candles.assert_not_called()


def test_two_hour_rotation_and_encrypted_restart(tmp_path,monkeypatch):
    monkeypatch.setenv("TRADEX_LEDGER",str(tmp_path/"desk.db"))
    monkeypatch.setenv("DHAN_ALLOW_TOTP","false")
    with authenticated(app) as c:
        uid=c.get(URL+"auth/me").json()["id"]
        factory=app.state.db
        from modules.M4_execution.connection import save_credentials
        old=token(NOW+timedelta(hours=2))
        new=token(NOW+timedelta(hours=24))
        save_credentials(factory,uid,"111111",old,True)
        account=Account.load(factory,uid)
        assert account.delay(NOW-timedelta(minutes=1))==60
        with patch("modules.M4_execution.gateways.dhan_auth.now_ist",return_value=NOW), patch("modules.M4_execution.gateways.dhan_auth.rotate",
                return_value=dict(dhanClientId="111111",accessToken=new)) as renew:
            with ThreadPoolExecutor(2) as pool:
                list(pool.map(lambda _:account.maintain(),range(2)))
            renew.assert_called_once_with("111111",old,False)
            assert account.pair(trading=True)[1]==new
            account.close()
            reloaded=Account.load(factory,uid)
            assert reloaded.delay(NOW)==22*3600
            assert reloaded.status()["lastRenewal"]
            with factory() as db:
                row=db.get(UserSettings,uid)
                assert new not in str(row.preferences) and new not in row.token
            reloaded.close()


def test_expired_token_regeneration_and_failure(tmp_path,monkeypatch):
    monkeypatch.setenv("TRADEX_LEDGER",str(tmp_path/"desk.db"))
    with authenticated(app) as c:
        uid=c.get(URL+"auth/me").json()["id"]
        factory=app.state.db
        from modules.M4_execution.connection import save_credentials
        old=token(NOW-timedelta(hours=2))
        save_credentials(factory,uid,"222222",old,True)
        account=Account.load(factory,uid)
        with patch("modules.M4_execution.gateways.dhan_auth.now_ist",return_value=NOW), patch("modules.M4_execution.gateways.dhan_auth.rotate",
                side_effect=ValueError("do not leak")) as rotate:
            account.maintain()
            account.maintain()
            rotate.assert_called_once_with("222222",old,True)
            assert "do not leak" not in str(account.status())
            with pytest.raises(PermissionError):
                account.pair(trading=True)
        account.close()


def test_generation_is_opt_in():
    from modules.M4_execution.gateways.dhan_auth import rotate
    with patch.dict(os.environ,DHAN_ALLOW_TOTP="false"),patch("modules.M4_execution.gateways.dhan_auth.HTTPSConnection") as conn:
        with pytest.raises(Denied):
            rotate("111","example",True)
        conn.assert_not_called()
    assert expiry("invalid") is None
    assert totp("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ",59)=="287082"
