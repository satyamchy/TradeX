from controllers import dashboard_controller as dashboard
from fastapi import APIRouter

backend_only = APIRouter()
backend_only.get("/", include_in_schema=False)(dashboard.startup_probe)
backend_only.get("/scanner", include_in_schema=False)(dashboard.startup_probe)

bundled = APIRouter()
bundled.get("/scanner", include_in_schema=False)(dashboard.scanner_page)

router = APIRouter()
router.head("/", include_in_schema=False)(dashboard.startup_probe)
router.get("/ping", include_in_schema=False)(dashboard.startup_probe)
router.get("/api/v1/health")(dashboard.health)
router.get("/api/v1/snapshot")(dashboard.snapshot)
router.websocket("/api/v1/events")(dashboard.desk_events)
