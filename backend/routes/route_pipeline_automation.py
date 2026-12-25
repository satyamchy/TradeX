from fastapi import APIRouter
from controllers.pipeline_automation_controller import get_automation_status, enable_automation, disable_automation, square_off_open_positions, get_recent_cycles, get_automation_settings, patch_automation_settings

router = APIRouter(prefix="/automation", tags=["automation"])
router.get("/status")(get_automation_status)
router.post("/enable")(enable_automation)
router.post("/disable")(disable_automation)
router.post("/square-off-open-positions")(square_off_open_positions)
router.get("/recent-cycles")(get_recent_cycles)
router.get("/settings")(get_automation_settings)
router.patch("/settings")(patch_automation_settings)
