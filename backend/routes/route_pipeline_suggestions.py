from fastapi import APIRouter
from controllers.pipeline_suggestions_controller import post_suggestion


router = APIRouter(prefix="/suggestions", tags=["suggestions"])
router.post("")(post_suggestion)
