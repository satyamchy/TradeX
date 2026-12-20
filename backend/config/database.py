import os
import sqlite3
from contextlib import closing, contextmanager
from app.shared.database import create_engine_for_database, create_session_factory
from config.settings import ROOT


def connect():
    url = os.environ["DATABASE_URL"]
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
    ledger().parent.mkdir(parents=True,exist_ok=True)
    if url.startswith("sqlite:///"):
        (ROOT / url[10:]).parent.mkdir(parents=True, exist_ok=True)
    return create_session_factory(create_engine_for_database(url))


def ledger():
    return ROOT / os.getenv("TRADEX_LEDGER", "data/desk.sqlite3")


def bind_ledger(user):
    # Migration 2: every row in this physical database belongs to its immutable owner.
    path = ledger() if user.legacy else ledger().with_name(user.id + ".sqlite3")
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS ledger_owner (id INTEGER PRIMARY KEY CHECK(id=1), user_id TEXT NOT NULL)")
        db.execute("INSERT OR IGNORE INTO ledger_owner VALUES(1,?)", (user.id,))
        if db.execute("SELECT user_id FROM ledger_owner").fetchone() != (user.id,):
            raise RuntimeError("Ledger ownership mismatch")
    migrate_ownership(path,user.id)
    return path


def migrate_ownership(path, uid):
    # Fixed generated columns preserve the legacy positional inserts and cannot be reassigned.
    from uuid import UUID
    owner = UUID(uid).hex
    tables = ("wallets","events","requests","audit","guardian","guardian_events",
              "guardian_commands","screens","screen_rows","screen_profiles","screen_inputs")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ledger_user ON ledger_owner(user_id)")
        for table in tables:
            columns = {row[1] for row in db.execute(f"PRAGMA table_xinfo({table})")}
            if columns and "user_id" not in columns:
                db.execute(f"ALTER TABLE {table} ADD COLUMN user_id TEXT GENERATED ALWAYS AS ('{owner}') VIRTUAL REFERENCES ledger_owner(user_id)")


@contextmanager
def ledger_transaction(path):
    with closing(sqlite3.connect(path, timeout=4)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        yield db
