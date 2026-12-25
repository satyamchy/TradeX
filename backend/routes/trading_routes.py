from fastapi import APIRouter
from app.desk.router import router as paper
from app.desk.scanner.routes import router as scanner
from modules.M5_position_monitoring.agents.position_guardian.routes import router as guardian
from controller.trading_controller import snapshot as snapshot
from routes.workspace_routes import router as workspace

router = APIRouter()
# Paper routes serve Market Watch, Strategies and Signals, Backtesting and Trading.
# Scanner routes serve Stock Scanner. Guardian routes serve Positions and Holdings.
for routes in (paper,scanner,guardian,workspace):
    router.include_router(routes)
