"""Compatibility imports. The implementation lives in app.api.auth."""

from app.api.auth import (
    router,
    LoginRequest,
    login,
    logout,
    session,
)

__all__ = [
    "router",
    "LoginRequest",
    "login",
    "logout",
    "session",
]
