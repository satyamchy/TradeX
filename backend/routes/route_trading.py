from fastapi import APIRouter
from routes.route_paper import router as paper
from routes.m1_discovery_routes import router as scanner
from typing import Literal
from fastapi import Header, Request
from controllers import trading_controller
from schemas.guardian_schema import Command
from routes.route_workspace import router as workspace

guardian = APIRouter(prefix="/api/v1/guardian",tags=["M5 · Position Guardian"])


# Positions and Holdings portfolio data, also included in the desk snapshot.
@guardian.get("")
def portfolio(request:Request):
    """Current long positions and paper exit state. Real books are read only."""
    return trading_controller.portfolio(request.state.desk)


# Positions and Holdings history for a selected position.
@guardian.get("/history")
def guardian_events(position:str,request:Request):
    return trading_controller.guardian_events(request.state.desk, position)


# Positions and Holdings analysis, exit rules and paper sale approvals.
@guardian.post("")
def command(body:Command,request:Request,x_tradex:Literal["local"]=Header()):  # noqa: V107 - framework parameter
    """Research, set monitoring rules, or confirm a specific paper LIMIT exit."""
    return trading_controller.guardian_command(request.state.desk, body)


router = APIRouter()


router.post("/api/v1/broker/refresh")(trading_controller.refresh_account)
router.post("/api/v1/monitor/refresh")(trading_controller.refresh_monitor)


@router.get("/api/v1/activity")
def activity(request: Request):
    return trading_controller.activity(request.state.desk)

# Paper routes serve Market Watch, Strategies and Signals, Backtesting and Trading.
# Scanner routes serve Stock Scanner. Guardian routes serve Positions and Holdings.
for routes in (paper,scanner,guardian,workspace):
    router.include_router(routes)
