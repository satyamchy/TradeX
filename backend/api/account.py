"""Compatibility imports. The implementation lives in app.api.account."""

from app.api.account import (
    router,
    DhanCredentialsRequest,
    get_funds,
    get_positions,
    get_orders,
    put_dhan_credentials,
)

__all__ = [
    "router",
    "DhanCredentialsRequest",
    "get_funds",
    "get_positions",
    "get_orders",
    "put_dhan_credentials",
]
