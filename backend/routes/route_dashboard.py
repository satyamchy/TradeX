from fastapi import APIRouter
from controllers import dashboard_controller as dashboard

router = APIRouter()
router.head("/", include_in_schema=False)(dashboard.startup_probe)
router.get("/api/v1/health")(dashboard.health)
router.get("/api/v1/snapshot")(dashboard.snapshot)
router.websocket("/api/v1/events")(dashboard.desk_events)
router.get("/scanner", include_in_schema=False)(dashboard.scanner_page)
