from fastapi import Depends, HTTPException, Query, Request

from modules.M1_stock_selection.discovery import discover_stocks
from schemas.m1_discovery_schema import UNIVERSES, Forward, Profile
from schemas.m1_discovery_schema import Saved


def desk(request:Request):
    if request.method=="POST" and request.headers.get("x-tradex")!="local":
        raise HTTPException(403,"Use the local dashboard")
    return request.state.desk.scanner


# Stock Scanner symbol search.
def search(q:str=Query(min_length=1,max_length=80), s=Depends(desk)):
    return {"rows":s.index.search(q)}


# Stock Scanner universe picker.
def universes():
    return {"rows":UNIVERSES}


# Stock Scanner strategy choices and defaults.
def strategies():
    return {"rows":["Momentum","Unusual volume","EMA 50 > 200","Breakout"],"defaults":Profile().model_dump()}


# Stock Scanner starts a scan.
def run(q:Profile,s=Depends(desk)):
    try:
        return discover_stocks(s, q)
    except RuntimeError as exc:
        raise HTTPException(409,str(exc)) from None


# Stock Scanner history picker.
def history(s=Depends(desk)):
    return {"rows":s.store.history()}


# Stock Scanner saved configuration list.
def profiles(s=Depends(desk)):
    return {"profiles":s.store.profiles()}


# Stock Scanner saves a configuration.
def save(body:Saved,s=Depends(desk)):
    return {"profiles":s.store.profiles(body.name,body.config)}


# Stock Scanner results send shortlisted stocks for technical analysis.
def forward(body:Forward,s=Depends(desk)):
    try:
        return s.forward(body.id,body.symbols,mode=body.analysis_mode)
    except (KeyError,ValueError) as exc:
        raise HTTPException(422,str(exc)) from None


# Stock Scanner progress panel stops an active scan.
def stop(key:str,s=Depends(desk)):
    try:
        return s.stop(key)
    except KeyError:
        raise HTTPException(404,"No active scan with this ID") from None


# Stock Scanner progress and status.
def status(key:str,s=Depends(desk)):
    if s.current and s.current["id"]==key:
        return s.current
    try:
        return s.store.get(key)
    except KeyError:
        raise HTTPException(404,"Unknown scan") from None


# Stock Scanner results table.
def results(key:str,s=Depends(desk)):
    return {"scan":status(key,s),"rows":s.store.rows(key)}


# Stock Scanner detail panel for one symbol.
def details(key:str,symbol:str,s=Depends(desk)):
    try:
        return s.store.detail(key,symbol)
    except KeyError:
        raise HTTPException(404,"Unknown scan or stock") from None
