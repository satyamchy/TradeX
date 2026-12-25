"""Injected SQLAlchemy 2.x database/session infrastructure."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from sqlalchemy import URL, create_engine, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config.settings import ROOT, settings


class Base(DeclarativeBase):
    """Metadata base for new SQLAlchemy-owned tables."""


def database_url(database_path: str | Path) -> URL:
    """Build a portable SQLite URL from the configured legacy database path."""
    raw = str(database_path)
    if "://" in raw:
        return make_url(raw)
    path = Path(raw)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[1] / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return URL.create("sqlite", database=str(path))


def create_engine_for_database(database_path: str | Path, **options: Any) -> Engine:
    """Create one engine. No schema is created implicitly."""
    url = database_url(database_path)
    connect_args: dict[str, Any] = {}
    if url.get_backend_name() == "sqlite":
        connect_args = {"check_same_thread": False, "timeout": 30}
    engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True, **options)

    if url.get_backend_name() == "sqlite":

        @event.listens_for(engine, "connect")
        def _sqlite_connection_pragmas(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return an injected session factory with explicit transaction scopes."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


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


@contextmanager
def legacy_connection() -> Iterator[sqlite3.Connection]:
    """Yield one legacy CRUD connection and always close it on exit."""
    conn = sqlite3.connect(legacy_path(), timeout=30)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
        conn.execute("PRAGMA foreign_keys=ON")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def legacy_path() -> str:
    return _resolve_path(settings.database_path)


def _resolve_path(path: str) -> str:
    from pathlib import Path

    candidate = Path(path)
    if candidate.is_absolute():
        return str(candidate)
    return str(Path(__file__).resolve().parents[1] / candidate)


def activity_connection(database: str, *, uri: bool, timeout: int) -> sqlite3.Connection:
    return sqlite3.connect(database, uri=uri, timeout=timeout)
