from fastapi import APIRouter
from controllers import auth_controller as auth

router = APIRouter(prefix="/api/v1/auth")
# Login form. The frontend opens Dashboard after sign-in.
router.post("/login")(auth.login)
# All signed-in pages use the current account and Profile controls.
router.get("/me")(auth.me)
# Sidebar and Profile sign-out return the user to Login.
router.post("/logout")(auth.logout)
# Profile > Account changes the password and returns to Login.
router.post("/password")(auth.password)
# Profile > Controls saves a trading or analysis switch.
router.post("/controls")(auth.controls)
