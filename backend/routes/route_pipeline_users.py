from fastapi import APIRouter
from controllers.pipeline_users_controller import get_users, post_user, patch_user

router = APIRouter(prefix="/users", tags=["users"])
router.get("")(get_users)
router.post("")(post_user)
router.patch("/{user_id}")(patch_user)
