"""Compatibility imports. The implementation lives in app.api.users."""

from app.api.users import (
    router,
    CreateUserRequest,
    UpdateUserRequest,
    get_users,
    post_user,
    patch_user,
)

__all__ = [
    "router",
    "CreateUserRequest",
    "UpdateUserRequest",
    "get_users",
    "post_user",
    "patch_user",
]
