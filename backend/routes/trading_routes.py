from fastapi import APIRouter
from app.desk.router import router as paper
from app.desk.scanner.routes import router as scanner
from modules.M5_position_monitoring.agents.position_guardian.routes import router as guardian
from controller.trading_controller import snapshot

router = APIRouter()
for routes in (paper,scanner,guardian):
    router.include_router(routes)
