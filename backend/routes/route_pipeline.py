"""Versioned API composition with the existing routes mounted as adapters."""

from fastapi import APIRouter

from routes.route_activity import router as activity_router
from config.settings import settings
from routes.route_pipeline_account import router as account_router
from routes.route_pipeline_auth import router as auth_router
from routes.route_pipeline_events import router as events_router
from routes.m1_pipeline_screener_routes import router as screener_router
from routes.route_pipeline_users import router as users_router
from routes.m2_pipeline_analysis_jobs_routes import router as analysis_jobs_router
from routes.m3_pipeline_paper_trading_routes import router as paper_trading_router
from routes.m1_pipeline_stock_selection_routes import router as stock_selection_router

router = APIRouter()

for compatibility_router in (
    auth_router,
    users_router,
    account_router,
    screener_router,
    events_router,
):
    router.include_router(compatibility_router)

router.include_router(analysis_jobs_router)
router.include_router(stock_selection_router)
router.include_router(paper_trading_router)
router.include_router(activity_router)

# Compatibility trading routes run only alongside their original paper scheduler.
if settings.legacy_paper_automation:
    from routes.route_pipeline_automation import router as automation_router
    from routes.route_pipeline_manual_orders import router as manual_orders_router
    from routes.route_pipeline_suggestions import router as suggestions_router

    for legacy_router in (automation_router, manual_orders_router, suggestions_router):
        router.include_router(legacy_router)
