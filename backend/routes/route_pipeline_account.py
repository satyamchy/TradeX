from fastapi import APIRouter
from controllers.pipeline_account_controller import get_funds, get_positions, get_orders, put_dhan_credentials

router = APIRouter(prefix="/account", tags=["account"])
router.get("/funds")(get_funds)
router.get("/positions")(get_positions)
router.get("/orders")(get_orders)
router.put("/dhan-credentials")(put_dhan_credentials)
