"""Collect model-reported tokens for one research run, including observed retries."""

from contextlib import ExitStack, contextmanager
from modules.M6_activity.events import active


@contextmanager
def reported_usage():
    from langchain_core.callbacks import get_usage_metadata_callback

    counts = {}
    with ExitStack() as callbacks:
        callback = callbacks.enter_context(get_usage_metadata_callback())
        if active():
            try:
                from modules.M6_activity.model_usage import model_observer
                callbacks.enter_context(model_observer())
                from .data_observer import attach_data_observers
                attach_data_observers()
            except Exception:
                pass
        try:
            yield counts
        finally:
            usage = callback.usage_metadata.values()
            if usage:
                for field in ("input_tokens", "output_tokens", "total_tokens"):
                    counts[field] = sum(model.get(field, 0) for model in usage)
