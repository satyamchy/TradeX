"""Register observation around the existing TradingAgents data-provider adapters."""

from functools import wraps
from threading import Lock

from modules.M6_activity.activity import operation
from modules.M6_activity.events import active


_lock = Lock()


def _observed(fn, provider, method):
    @wraps(fn)
    def call(*args, **kwargs):
        if not active():
            return fn(*args, **kwargs)
        with operation("M2", "vendor_fetch", provider=provider, method=method) as event:
            result = fn(*args, **kwargs)
            if isinstance(result, (str, list, dict)):
                event["result_length"] = len(result)
            if isinstance(result, str) and result.startswith(("DATA_UNAVAILABLE", "NO_DATA_AVAILABLE", "<unavailable")):
                event["error"] = "DATA_UNAVAILABLE"
            return result
    call._trade_activity = True
    return call


def attach_data_observers():
    from tradingagents.dataflows.router import VENDOR_METHODS
    from tradingagents.agents.analysts import sentiment_analyst

    with _lock:
        for method, providers in VENDOR_METHODS.items():
            for provider, fn in list(providers.items()):
                if callable(fn) and not getattr(fn, "_trade_activity", False):
                    providers[provider] = _observed(fn, provider, method)
        for name, provider in (("fetch_reddit_posts", "reddit"), ("fetch_stocktwits_messages", "stocktwits")):
            fn = getattr(sentiment_analyst, name)
            if not getattr(fn, "_trade_activity", False):
                setattr(sentiment_analyst, name, _observed(fn, provider, name))
