"""Compatibility imports. The implementation lives in app.api.v1.stock_selection."""

from app.api.v1.stock_selection import (
    router,
    create_candidates,
    list_candidates,
    get_candidate,
)

__all__ = [
    "router",
    "create_candidates",
    "list_candidates",
    "get_candidate",
]
