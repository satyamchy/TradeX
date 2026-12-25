from fastapi import APIRouter
from controller.broker_controller import connect, connect_environment

router = APIRouter(prefix="/api/v1")
router.post("/broker/environment")(connect_environment)
router.post("/broker")(connect)
