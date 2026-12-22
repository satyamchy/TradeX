from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request, Query, HTTPException
from app.desk.router import RULES,Study,market,Query as Instrument
from app.desk import research
from app.desk.scanner.models import Symbol
from app.desk.discovery import Schedule,Telegram,configure_notifications,preview
from app.trading.nse_session import now_ist
from modules.M3_decision_engine.comparison import compare
from pydantic import BaseModel, Field
from controller import workspace_controller as workspace

router=APIRouter(prefix="/api/v1")

# Activity timeline, notification bell and Stock Workspace journey.
@router.get("/timeline")
def timeline(request:Request,symbol:str|None=None,trace:str|None=None,offset:int=Query(0,ge=0),day:date|None=None,inbox:bool=False):
    return workspace.timeline(request.state.desk,symbol,trace,offset,day=day,inbox=inbox)


class Receipt(BaseModel):
    id:str=Field(max_length=64)
    read:bool


# Notification bell updates the current user's read state.
@router.post("/receipt")
def receipt(request:Request,body:Receipt):
    return workspace.receipt(request.state.desk,body)


class Strategy(BaseModel):
    atr:float|None=Field(None,ge=0.5,le=4)
    name:str=Field(pattern="^("+"|".join(RULES)+")$")
    enabled:bool


# Strategies > Library controls eligibility for automated paper entries.
@router.get("/strategy-settings")
def settings(request:Request):
    return workspace.strategy_settings(request.state.desk)


@router.post("/strategy-settings")
def strategy(request:Request,body:Strategy):
    return workspace.strategy(request.state.desk,body)


# Strategies > Comparison uses the same completed candles across enabled rules.
@router.post("/compare")
def comparison(request:Request,body:Study):
    desk=request.state.desk
    if not desk.paper.agent_enabled("comparison"):
        raise HTTPException(409,"Strategy selector paused in Activity")
    return compare(desk,body,market(body,request),workspace.preference(desk,"strategies"))


# Discover > Schedule displays and updates backend discovery jobs.
@router.get("/schedule")
def schedule(request:Request):
    cfg=workspace.preference(request.state.desk,"schedule") or Schedule().model_dump()
    return {**cfg,"next":preview(cfg,now_ist())}


@router.post("/schedule")
def set_schedule(request:Request,body:Schedule):
    desk=request.state.desk
    if body.enabled and (body.profile not in desk.scanner.store.profiles() or body.start>"15:30"):
        raise HTTPException(422,"Choose a saved profile and a start between 08:00 and 15:30 IST")
    workspace.save_preference(desk,"schedule",body.model_dump())
    return schedule(request)


# Settings > Notifications. Secrets are write-only.
@router.get("/notifications")
def notifications(request:Request):
    cfg=workspace.preference(request.state.desk,"telegram")
    return dict(enabled=cfg.get("enabled",False),chat=cfg.get("chat",""),configured=bool(cfg.get("token")))


@router.post("/notifications")
def configure(request:Request,body:Telegram):
    try:
        return configure_notifications(request.state.desk,body)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None


class Research(Instrument):
    key:UUID
    kind:Literal["stock","test","review","strategy"]="stock"


# Settings > AI Providers never returns stored credentials.
@router.get("/providers")
def providers(request:Request):
    return research.settings(request.state.desk)


@router.post("/providers")
def provider(request:Request,body:research.Provider):
    return research.settings(request.state.desk,body)


# Stock Workspace > AI Research, provider test and Activity > Performance review.
@router.post("/research")
def single_stock(request:Request,body:Research):
    return research.analyse(request.state.desk,body)


class Watchlist(BaseModel):
    symbols:list[Symbol]=Field(max_length=12)


# Discover > Market Watch persists the user's watchlist across browsers.
@router.get("/watchlist")
def watchlist(request:Request):
    return workspace.preference(request.state.desk,"watchlist")


@router.post("/watchlist")
def set_watchlist(request:Request,body:Watchlist):
    return workspace.save_preference(request.state.desk,"watchlist",body.model_dump())


class AgentPreference(BaseModel):
    agent:Literal["discovery","ai","comparison","guardian","review","weekly"]
    enabled:bool


# Activity > Agents can pause optional operations only. Risk checks and protection stay active.
@router.get("/agents")
def agents(request:Request):
    return workspace.preference(request.state.desk,"agents")


@router.post("/agents")
def update_agent(request:Request,body:AgentPreference):
    desk=request.state.desk
    if body.agent=="weekly" and body.enabled:
        cfg=research.settings(desk)
        if not cfg["profiles"].get(cfg["default"],{}).get("configured"):
            raise HTTPException(422,"Save a provider first")
    return workspace.configure_agent(desk,body)


# Activity > Outcomes shows statistics only where an explicit link to a trade exists.
@router.get("/outcomes")
def outcomes(request:Request):
    return workspace.outcomes(request.state.desk)


class DailyStudy(Instrument):
    horizon:Literal["SWING","LONG_TERM"]


# Stock Workspace > Daily research. No intraday assumptions or order actions.
@router.post("/horizon")
def horizon(request:Request,body:DailyStudy):
    from modules.M3_decision_engine.horizons import report
    return report(request.state.desk,body)
