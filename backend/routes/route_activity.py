"""Authenticated modular activity routes."""
from fastapi import APIRouter
from controllers import activity_controller as activity

router = APIRouter(prefix="/activity", tags=["M6 activity and performance"])
router.get('')(activity.activities)
router.get('/errors')(activity.errors)
router.get('/durations')(activity.durations)
router.get('/timeline/{analysis_id}')(activity.timeline)
router.get('/usage')(activity.usage)
router.get('/performance')(activity.performance)
router.get('/health')(activity.health)
