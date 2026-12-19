from fastapi import APIRouter,Header,HTTPException,Request
from typing import Literal
from modules.M6_activity import events
from .schemas import Command
from .store import history

router = APIRouter(prefix="/api/v1/guardian",tags=["M5 · Position Guardian"])


@router.get("")
def portfolio(request:Request):
    """Current long positions and paper exit state. Real books are read only."""
    return {"rows":request.app.state.guardian.view()}


@router.get("/history")
def guardian_events(position:str,request:Request):
    if ":" in position and not position.startswith(request.app.state.guardian.scope+":"):
        raise HTTPException(404,"Unknown position")
    return {"rows":history(request.app.state.paper,position)}


@router.post("")
def command(body:Command,request:Request,x_tradex:Literal["local"]=Header()):
    """Research, set monitoring rules, or confirm a specific paper LIMIT exit."""
    token = events.install(request.app.state.activity)
    try:
        return request.app.state.guardian.command(body)
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from None
    finally:
        events.restore(token)



