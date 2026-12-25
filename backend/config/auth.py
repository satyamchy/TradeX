"""Authentication, authorization and credential encryption shared by routes."""
from models import accounts
import time
import jwt
from config.permissions import authorize



import os
import bcrypt
from fastapi import HTTPException, Request

from models import pipeline_account as db
from config.settings import settings

ROLES = ("admin", "trader", "viewer")


def hash_password(password: str) -> str:
    """Return a one-way password hash."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def password_matches(password: str, password_hash: str) -> bool:
    """Compare a password to its stored hash."""
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def ensure_admin() -> None:
    """Create the initial administrator only when the database has no users."""
    if db.user_count() or not settings.admin_password:
        return
    db.create_user(settings.admin_username, hash_password(settings.admin_password), "admin")


def current_user(request: Request) -> dict:
    """Return the active session user or raise 401."""
    user_id = request.session.get("user_id")
    if not user_id:
        raise HTTPException(status_code=401, detail="Login required")
    user = db.get_user(int(user_id))
    if user is None or user["disabled"]:
        raise HTTPException(status_code=401, detail="Login required")
    return user


def require_trader(request: Request) -> dict:
    """Require an enabled trader session."""
    user = current_user(request)
    if user["role"] != "trader":
        raise HTTPException(status_code=403, detail="Only a trader can do this")
    return user


def require_admin(request: Request) -> dict:
    """Require an enabled admin session."""
    user = current_user(request)
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Only an admin can do this")
    return user


def public_user(user: dict) -> dict:
    """Return browser-safe account fields; never include password/token data."""
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "disabled": user["disabled"],
        "dhan_saved": user["dhan_saved"],
        "automation_state": user["automation_state"],
        "automation_methods": user["automation_methods"],
        "trading_index": user.get("trading_index") or "NIFTY 50",
    }


def identity(factory, token, path):
    try:
        claims = jwt.decode(token or "", os.environ["JWT_SECRET"], algorithms=["HS256"],
                            options={"require":["exp","jti","sub"]})
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Sign in required") from None
    with factory() as db:
        user = accounts.session_user(db, claims["jti"], claims["sub"], int(time.time()))
        if not user:
            raise HTTPException(401, "Session expired")
        return user, claims["jti"], authorize(db, user, path)


def session_token(uid: str, sid: str, expires: int) -> str:
    return jwt.encode(dict(sub=uid, jti=sid, exp=expires), os.environ["JWT_SECRET"], algorithm="HS256")
