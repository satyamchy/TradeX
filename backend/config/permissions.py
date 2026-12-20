from fastapi import HTTPException
from models.accounts import User

AUTH = "/api/v1/auth/"
LOGIN = AUTH + "login"
SELF = {AUTH + name for name in ("me", "logout", "password")}
STREAM = {"/api/v1/snapshot", "/api/v1/events"}


def authorize(db, user, path):
    if path in SELF:
        return None
    if path.startswith("/api/v1/users"):
        if user.role != "OWNER":
            raise HTTPException(403, "Owner only")
        return None
    if user.role == "VIEWER":
        if path not in STREAM or not user.dashboard_id:
            raise HTTPException(403, "Dashboard access required")
        target = db.get(User, user.dashboard_id)
        if not target or not target.active or target.role == "VIEWER":
            raise HTTPException(403, "Dashboard unavailable")
        return target
    if user.role not in ("OWNER","TRADER"):
        raise HTTPException(403)
    return user
