"""Single-host jobs. A unique user + slot claim survives process restarts."""
import asyncio
import logging
from datetime import timedelta
from http.client import HTTPSConnection
from urllib.parse import urlencode
from uuid import uuid4
from utils.encryption import decrypt_secret, encrypt_secret
from utils.nse_session import now_ist,is_nse_cash_session_open,is_nse_holiday
from schemas.m1_discovery_schema import Profile
from models import trading as t


def discover_stocks(scanner, profile: Profile | dict):
    """Start a manual or scheduled scan on the supplied user-scoped scanner."""
    return scanner.start(Profile.model_validate(profile))


def start_due_profile(scanner, now=None):
    """Serialize simultaneous saved jobs behind the desk's single scanner."""
    now = now or now_ist()
    if not is_nse_cash_session_open(now.replace(second=0,microsecond=0)):
        return
    if scanner.thread and scanner.thread.is_alive():
        return
    for name, saved in scanner.store.profiles().items():
        if not saved.get("scheduleAt"):
            continue
        profile = Profile.model_validate(saved)
        hour, minute = map(int,profile.scheduleAt.split(":"))
        due = now.replace(hour=hour,minute=minute,second=0,microsecond=0)
        if not 0 <= (now-due).total_seconds() < 900:
            continue
        if not scanner.store.paper.agent_enabled("discovery"):
            return
        with scanner.store.paper.transaction() as db:
            if not db.claim("m1-profile",f"{due.isoformat()}:{name}"):
                continue
        return discover_stocks(scanner,profile.model_copy(update={"refresh":True}))


def slots(cfg,day):
    if day.weekday()>=5 or is_nse_holiday(day):
        return
    h,m=map(int,cfg["start"].split(":"))
    when=day.replace(hour=h,minute=m,second=0,microsecond=0)
    while when.strftime("%H:%M")<="15:30":
        if when.hour<9 or when.strftime("%H:%M")==cfg["start"] or is_nse_cash_session_open(when):
            yield when
        if not cfg["interval"]:
            break
        when+=timedelta(minutes=cfg["interval"])


def preview(cfg,now):
    if cfg.get("enabled"):
        for i in range(15):
            for slot in slots(cfg,now+timedelta(days=i)):
                if slot>now:
                    return slot.isoformat()


def run_due(desk,now):
    with desk.paper.transaction() as db:
        cfg=db.state(t.preferences,"name","schedule") or {}
        if not cfg.get("enabled") or not (db.state(t.preferences,"name","agents") or {}).get("discovery",True):
            return
        due=next((s for s in slots(cfg,now) if 0<=(now-s).total_seconds()<120),None)
        if not due or not db.claim("discovery",due.isoformat()):
            return
    error=None
    try:
        profile=desk.scanner.store.profiles()[cfg["profile"]]
        run=discover_stocks(desk.scanner, profile)
        action,key="Scheduled discovery started",run["id"]
    except Exception as exc:
        action,key="Scheduled discovery failed",uuid4().hex
        error=type(exc).__name__
    with desk.paper.transaction() as db:
        db.event("schedule",None,key,dict(action=action,module="M1",agent="StockDiscoveryAgent",
            profile=cfg["profile"],slot=due.isoformat(),error=error))


def configure_notifications(desk,body):
    with desk.paper.transaction() as db:
        prior=db.state(t.preferences,"name","telegram") or {}
        token=encrypt_secret(body.token) if body.token else prior.get("token")
        if body.enabled and not (token and body.chat):
            raise ValueError("Token and chat ID required")
        db.save(t.preferences,"name","telegram",dict(enabled=body.enabled,token=token,chat=body.chat,
            since=now_ist().isoformat()))
    return {"enabled":body.enabled,"chat":body.chat,"configured":bool(token)}


def notify(desk):
    from modules.M6_activity.workspace import timeline
    with desk.paper.transaction() as db:
        cfg=db.state(t.preferences,"name","telegram") or {}
    if not cfg.get("enabled"):
        return
    rows=[r for r in timeline(desk,limit=50,inbox=True)["rows"] if r["at"]>cfg["since"] and r["action"]!="NO_TRADE"]
    if not rows:
        return
    with desk.paper.transaction() as db:
        if db.state(t.preferences,"name","telegram")!=cfg or not db.claim("telegram",rows[0]["id"]):
            return
    text="TradeX PAPER · Review in the authenticated dashboard\n"+"\n".join(
        f'{r["symbol"] or ""} {r["action"]}' for r in rows[:10])
    conn=HTTPSConnection("api.telegram.org",timeout=8)
    try:
        conn.request("POST","/bot"+decrypt_secret(cfg["token"])+"/sendMessage",
                     urlencode({"chat_id":cfg["chat"],"text":text}),{"Content-Type":"application/x-www-form-urlencoded"})
        if conn.getresponse().status!=200:
            raise ValueError("Delivery failed")
    finally:
        conn.close()
    with desk.paper.transaction() as db:
        if db.state(t.preferences,"name","telegram")==cfg:
            db.save(t.preferences,"name","telegram",{**cfg,"since":rows[0]["at"]})


def review_due(desk,now):
    if not (now.weekday()==4 and now.hour==16 and now.minute<5 and desk.paper.controls["ai_analysis"]):
        return
    if not desk.paper.agent_enabled("weekly") or not desk.paper.agent_enabled("review"):
        return
    with desk.paper.transaction() as db:
        if not db.claim("weekly-review",now.date().isoformat()):
            return
    from types import SimpleNamespace
    from modules.M2_tradingagents.analysis.research import analyse
    analyse(desk,SimpleNamespace(key=uuid4(),kind="review",journey=None))


async def worker(desk):
    while True:
        try:
            await asyncio.to_thread(run_due,desk,now_ist())
            await asyncio.to_thread(notify,desk)
            await asyncio.to_thread(review_due,desk,now_ist())
        except Exception as exc:
            logging.warning("Desk scheduling or delivery unavailable (%s)",type(exc).__name__)
        await asyncio.sleep(25)
