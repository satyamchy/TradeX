from fastapi import APIRouter
from controllers.m1_pipeline_screener_controller import get_nifty50_ranking

router = APIRouter(prefix="/screener", tags=["screener"])
router.get("/nifty50")(get_nifty50_ranking)
