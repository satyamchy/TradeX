from fastapi import APIRouter
from controller import user_controller as users

router = APIRouter(prefix="/api/v1/users")
router.get("")(users.users)
router.post("")(users.create)
router.post("/{uid}")(users.update)
