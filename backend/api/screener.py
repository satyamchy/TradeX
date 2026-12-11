"""Compatibility imports. The implementation lives in app.api.screener."""

from app.api.screener import (
    router,
    get_nifty50_ranking,
)

__all__ = [
    "router",
    "get_nifty50_ranking",
]
