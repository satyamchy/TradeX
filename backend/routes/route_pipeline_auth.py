from fastapi import APIRouter
from controllers.pipeline_auth_controller import login, logout, session

router = APIRouter(prefix="/auth", tags=["auth"])
router.post("/login")(login)
router.post("/logout")(logout)
router.get("/session")(session)
