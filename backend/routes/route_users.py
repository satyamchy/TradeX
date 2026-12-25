from fastapi import APIRouter
from controllers import user_controller as users

router = APIRouter(prefix="/api/v1/users")
# Profile > User Management lists accounts for the owner.
router.get("")(users.users)
# Profile > User Management creates a new account.
router.post("")(users.create)
# Profile > User Management saves access changes for one account.
router.post("/{uid}")(users.update)
