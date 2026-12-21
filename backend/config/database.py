import os
from app.shared.database import create_engine_for_database, create_session_factory
from config.settings import ROOT


def connect():
    url = os.environ["DATABASE_URL"]
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
    if url.startswith("sqlite:///"):
        (ROOT / url[10:]).parent.mkdir(parents=True, exist_ok=True)
    return create_session_factory(create_engine_for_database(url,hide_parameters=True))


def ledger():
    return ROOT / os.getenv("TRADEX_LEDGER", "data/desk.sqlite3")
