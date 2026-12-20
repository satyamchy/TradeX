from fastapi import APIRouter
from controller.broker_controller import connect

router = APIRouter(prefix="/api/v1")
router.post("/broker")(connect)
