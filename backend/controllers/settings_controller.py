from datetime import date

from fastapi import HTTPException, Query, Request

from controllers import workspace_controller as workspace
from controllers.trading_controller import market
from modules.M1_stock_selection.discovery import configure_notifications, preview
from modules.M2_tradingagents.analysis import research
from modules.M2_tradingagents.analysis.comparison import compare
from schemas.ai_provider_schema import Provider
from schemas.schedule_schema import Schedule, Telegram
from schemas.trading_schema import Study
from schemas.workspace_schema import (
    AgentPreference,
    DailyStudy,
    Receipt,
    Research,
    Strategy,
    Watchlist,
)
from utils.nse_session import now_ist


# Activity timeline, notification bell and Stock Workspace journey.
def timeline(request:Request,symbol:str|None=None,trace:str|None=None,offset:int=Query(0,ge=0),day:date|None=None,inbox:bool=False):
    return workspace.timeline(request.state.desk,symbol,trace,offset,day=day,inbox=inbox)


# Notification bell updates the current user's read state.
def receipt(request:Request,body:Receipt):
    return workspace.receipt(request.state.desk,body)


# Strategies > Library controls eligibility for automated paper entries.
def settings(request:Request):
    return workspace.strategy_settings(request.state.desk)


def strategy(request:Request,body:Strategy):
    return workspace.strategy(request.state.desk,body)


# Strategies > Comparison uses the same completed candles across enabled rules.
def comparison(request:Request,body:Study):
    desk=request.state.desk
    if not desk.paper.agent_enabled("comparison"):
        raise HTTPException(409,"Strategy selector paused in Activity")
    return compare(desk,body,market(desk, body),workspace.preference(desk,"strategies"))


# Discover > Schedule displays and updates backend discovery jobs.
def schedule(request:Request):
    cfg=workspace.preference(request.state.desk,"schedule") or Schedule().model_dump()
    return {**cfg,"next":preview(cfg,now_ist())}


def set_schedule(request:Request,body:Schedule):
    desk=request.state.desk
    if body.enabled and (body.profile not in desk.scanner.store.profiles() or body.start>"15:30"):
        raise HTTPException(422,"Choose a saved profile and a start between 08:00 and 15:30 IST")
    workspace.save_preference(desk,"schedule",body.model_dump())
    return schedule(request)


# Settings > Notifications. Secrets are write-only.
def notifications(request:Request):
    cfg=workspace.preference(request.state.desk,"telegram")
    return dict(enabled=cfg.get("enabled",False),chat=cfg.get("chat",""),configured=bool(cfg.get("token")))


def configure(request:Request,body:Telegram):
    try:
        return configure_notifications(request.state.desk,body)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None


# Settings > AI Providers never returns stored credentials.
def providers(request:Request):
    return research.settings(request.state.desk)


def provider(request:Request,body:Provider):
    return research.settings(request.state.desk,body)


# Stock Workspace > AI Research, provider test and Activity > Performance review.
def single_stock(request:Request,body:Research):
    return research.analyse(request.state.desk,body)


# Discover > Market Watch persists the user's watchlist across browsers.
def watchlist(request:Request):
    return workspace.preference(request.state.desk,"watchlist")


def set_watchlist(request:Request,body:Watchlist):
    return workspace.save_preference(request.state.desk,"watchlist",body.model_dump())


# Activity > Agents can pause optional operations only. Risk checks and protection stay active.
def agents(request:Request):
    return workspace.preference(request.state.desk,"agents")


def update_agent(request:Request,body:AgentPreference):
    desk=request.state.desk
    if body.agent=="weekly" and body.enabled:
        cfg=research.settings(desk)
        if not cfg["profiles"].get(cfg["default"],{}).get("configured"):
            raise HTTPException(422,"Save a provider first")
    return workspace.configure_agent(desk,body)


# Activity > Outcomes shows statistics only where an explicit link to a trade exists.
def outcomes(request:Request):
    return workspace.outcomes(request.state.desk)


# Stock Workspace > Daily research. No intraday assumptions or order actions.
def horizon(request:Request,body:DailyStudy):
    from modules.M2_tradingagents.analysis.horizons import report
    return report(request.state.desk,body)
