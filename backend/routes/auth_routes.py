from fastapi import APIRouter
from controller import auth_controller as auth

router = APIRouter(prefix="/api/v1/auth")
router.post("/login")(auth.login)
router.get("/me")(auth.me)
router.post("/logout")(auth.logout)
router.post("/password")(auth.password)
