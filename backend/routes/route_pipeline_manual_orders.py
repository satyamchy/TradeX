from fastapi import APIRouter
from controllers.pipeline_manual_orders_controller import place_manual_intraday_order, close_position, post_delivery, get_pending, post_execute, post_reject, cancel_intraday_order

router = APIRouter(prefix="/orders", tags=["orders"])
router.post("/intraday")(place_manual_intraday_order)
router.post("/close")(close_position)
router.post("/delivery")(post_delivery)
router.get("/pending")(get_pending)
router.post("/pending/{pending_id}/execute")(post_execute)
router.post("/pending/{pending_id}/reject")(post_reject)
router.delete("/{dhan_order_id}")(cancel_intraday_order)
