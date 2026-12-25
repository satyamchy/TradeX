from fastapi import APIRouter
from controllers.pipeline_events_controller import get_events


router = APIRouter(prefix="/events", tags=["events"])
router.get("")(get_events)
