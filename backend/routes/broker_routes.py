from fastapi import APIRouter
from controller.broker_controller import connect

router = APIRouter(prefix="/api/v1")
# Profile > Settings connects or renews the read-only Dhan account.
router.post("/broker")(connect)
