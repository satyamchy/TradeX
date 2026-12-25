from fastapi import APIRouter,Depends,HTTPException,Request,Query
from pydantic import BaseModel,Field
from .models import Profile,Forward,UNIVERSES


def desk(request:Request):
    if request.method=="POST" and request.headers.get("x-tradex")!="local":
        raise HTTPException(403,"Use the local dashboard")
    return request.state.desk.scanner


router = APIRouter(prefix="/api/v1",tags=["Stock scanner"])


# Stock Scanner symbol search.
@router.get("/stocks/search")
def search(q:str=Query(min_length=1,max_length=80), s=Depends(desk)):
    return {"rows":s.index.search(q)}


# Stock Scanner universe picker.
@router.get("/scanner/universes")
def universes():
    return {"rows":UNIVERSES}


# Stock Scanner strategy choices and defaults.
@router.get("/scanner/strategies")
def strategies():
    return {"rows":["Momentum","Unusual volume","EMA 50 > 200","Breakout"],"defaults":Profile().model_dump()}


# Stock Scanner starts a scan.
@router.post("/scanner/run")
def run(q:Profile,s=Depends(desk)):
    try:
        return s.start(q)
    except RuntimeError as exc:
        raise HTTPException(409,str(exc)) from None


# Stock Scanner history picker.
@router.get("/scanner/history")
def history(s=Depends(desk)):
    return {"rows":s.store.history()}


# Stock Scanner saved configuration list.
@router.get("/scanner/profiles")
def profiles(s=Depends(desk)):
    return {"profiles":s.store.profiles()}


class Saved(BaseModel):
    name:str=Field(min_length=1,max_length=60)
    config:Profile


# Stock Scanner saves a configuration.
@router.post("/scanner/profiles")
def save(body:Saved,s=Depends(desk)):
    return {"profiles":s.store.profiles(body.name,body.config)}


# Stock Scanner results send shortlisted stocks for technical analysis.
@router.post("/scanner/forward-to-analysis")
def forward(body:Forward,s=Depends(desk)):
    try:
        return s.forward(body.id,body.symbols)
    except (KeyError,ValueError) as exc:
        raise HTTPException(422,str(exc)) from None


# Stock Scanner progress panel stops an active scan.
@router.post("/scanner/{key}/stop")
def stop(key:str,s=Depends(desk)):
    try:
        return s.stop(key)
    except KeyError:
        raise HTTPException(404,"No active scan with this ID") from None


# Stock Scanner progress and status.
@router.get("/scanner/{key}/status")
def status(key:str,s=Depends(desk)):
    if s.current and s.current["id"]==key:
        return s.current
    try:
        return s.store.get(key)
    except KeyError:
        raise HTTPException(404,"Unknown scan") from None


# Stock Scanner results table.
@router.get("/scanner/{key}/results")
def results(key:str,s=Depends(desk)):
    return {"scan":status(key,s),"rows":s.store.rows(key)}


# Stock Scanner detail panel for one symbol.
@router.get("/scanner/{key}/results/{symbol}")
def details(key:str,symbol:str,s=Depends(desk)):
    try:
        return s.store.detail(key,symbol)
    except KeyError:
        raise HTTPException(404,"Unknown scan or stock") from None
