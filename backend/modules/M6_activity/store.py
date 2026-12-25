from contextlib import contextmanager
from models.activity_log import ActivityStore

@contextmanager
def standalone_recording():
    """CLI research has its own administrative namespace in the same event store."""
    from . import events

    try:
        from config.settings import settings
        from config.database import database_url
        store = ActivityStore.open(database_url(settings.database_path).database)
    except Exception:
        store = None
    token = events.install(store)
    try:
        with events.scope(events.STANDALONE_OWNER):
            yield
    finally:
        events.restore(token)
        if store:
            store.stop()
