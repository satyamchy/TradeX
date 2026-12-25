from fastapi import APIRouter,Header,HTTPException,Request
from typing import Literal
from modules.M6_activity import events
from .schemas import Command
from .store import history

router = APIRouter(prefix="/api/v1/guardian",tags=["M5 · Position Guardian"])


# Positions and Holdings portfolio data, also included in the desk snapshot.
@router.get("")
def portfolio(request:Request):
    """Current long positions and paper exit state. Real books are read only."""
    return {"rows":request.state.desk.guardian.view()}


# Positions and Holdings history for a selected position.
@router.get("/history")
def guardian_events(position:str,request:Request):
    if ":" in position and not position.startswith(request.state.desk.guardian.scope+":"):
        raise HTTPException(404,"Unknown position")
    return {"rows":history(request.state.desk.paper,position)}


# Positions and Holdings analysis, exit rules and paper sale approvals.
@router.post("")
def command(body:Command,request:Request,x_tradex:Literal["local"]=Header()):  # noqa: V107 - framework parameter
    """Research, set monitoring rules, or confirm a specific paper LIMIT exit."""
    token = events.install(request.state.desk.activity)
    try:
        return request.state.desk.guardian.command(body)
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from None
    finally:
        events.restore(token)
