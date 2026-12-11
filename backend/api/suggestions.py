"""Compatibility imports. The implementation lives in app.api.suggestions."""

from app.api.suggestions import (
    router,
    post_suggestion,
)

__all__ = [
    "router",
    "post_suggestion",
]
