"""Bounded, best-effort delivery to an isolated SQLite WAL database."""

from contextlib import closing, contextmanager
import json
import logging
from pathlib import Path
from queue import Empty, Full, Queue
import sqlite3
from threading import Event, Thread
from time import monotonic
from uuid import uuid4


logger = logging.getLogger(__name__)
SCHEMA = """
CREATE TABLE IF NOT EXISTS activity (
 event_id TEXT NOT NULL, timestamp TEXT NOT NULL, owner INTEGER NOT NULL,
 correlation_id TEXT NOT NULL, symbol TEXT, module TEXT NOT NULL, action TEXT NOT NULL,
 status TEXT NOT NULL, duration_ms REAL NOT NULL, input TEXT NOT NULL, output TEXT NOT NULL,
 error TEXT, PRIMARY KEY(owner, module, action, event_id)
);
CREATE TABLE IF NOT EXISTS analysis_features (
 owner INTEGER NOT NULL, analysis_id TEXT NOT NULL, dimension TEXT NOT NULL, name TEXT NOT NULL,
 PRIMARY KEY(owner,analysis_id,dimension,name)
);
CREATE TABLE IF NOT EXISTS activity_links (
 owner INTEGER NOT NULL, entity TEXT NOT NULL, correlation TEXT NOT NULL, symbol TEXT, seen TEXT NOT NULL,
 PRIMARY KEY(owner,entity)
);
CREATE INDEX IF NOT EXISTS activity_trace ON activity(owner,correlation_id,timestamp);
CREATE INDEX IF NOT EXISTS activity_time ON activity(owner,timestamp);
CREATE INDEX IF NOT EXISTS activity_module ON activity(owner,module,timestamp);
CREATE INDEX IF NOT EXISTS activity_symbol ON activity(owner,symbol,timestamp);
"""


class ActivityStore:
    def __init__(self, trading_database):
        if trading_database in (None, "", ":memory:"):
            self.writer_uri = self.reader_uri = f"file:activity-{uuid4()}?mode=memory&cache=shared"
        else:
            path = Path(str(trading_database) + ".activity.sqlite3").resolve()
            self.writer_uri = path.as_uri()
            self.reader_uri = self.writer_uri + "?mode=ro"
        self.queue = Queue(maxsize=4096)
        self.stopping = Event()
        self.ready = Event()
        self.dropped = 0
        self.thread = Thread(target=self._run, name="activity-writer", daemon=True)

    @classmethod
    def open(cls, database):
        try:
            store = cls(database)
            store.start()
            return store
        except Exception:
            logger.warning("Activity tracking is unavailable for this process")
            return None

    def offer(self, event):
        try:
            self.queue.put_nowait(event)
        except Full:
            self.dropped += 1

    def start(self):
        self.thread.start()

    def stop(self):
        self.stopping.set()
        if self.thread.is_alive():
            self.thread.join(timeout=2)

    @contextmanager
    def reader(self):
        if not self.ready.is_set():
            raise sqlite3.OperationalError("Activity database unavailable")
        with closing(sqlite3.connect(self.reader_uri, uri=True, timeout=1)) as db:
            db.execute("PRAGMA query_only=ON")
            db.row_factory = sqlite3.Row
            yield db

    def _run(self):
        while not self.stopping.is_set() or not self.queue.empty():
            try:
                with closing(sqlite3.connect(self.writer_uri, uri=True, timeout=1)) as db:
                    db.execute("PRAGMA journal_mode=WAL")
                    db.executescript(SCHEMA)
                    self.ready.set()
                    self._write(db)
            except (sqlite3.Error, OSError):
                self.ready.clear()
                logger.warning("Activity store unavailable. Retrying in five seconds")
                if self.stopping.wait(5):
                    return

    def _write(self, db):
        next_cleanup = 0
        while not self.stopping.is_set() or not self.queue.empty():
            if monotonic() >= next_cleanup:
                with db:
                    db.execute("DELETE FROM activity WHERE timestamp < strftime('%Y-%m-%dT%H:%M:%f','now','-90 days')")
                    db.execute("DELETE FROM activity_links WHERE seen < strftime('%Y-%m-%dT%H:%M:%f','now','-90 days')")
                next_cleanup = monotonic() + 3600
            try:
                batch = [self.queue.get(timeout=0.2)]
            except Empty:
                continue
            while len(batch) < 128:
                try:
                    batch.append(self.queue.get_nowait())
                except Empty:
                    break
            try:
                with db:
                    for row in batch:
                        self._append(db, row)
            except sqlite3.Error:
                self.dropped += len(batch)
                raise

    @staticmethod
    def _append(db, row):
        key, stamp, owner, corr, symbol, module, action, status, duration, inputs, outputs, error = row
        link = db.execute("SELECT correlation,symbol FROM activity_links WHERE owner=? AND entity=?",
                          (owner, corr)).fetchone()
        if link:
            corr = link[0]
            symbol = symbol or link[1]
        if not symbol and inputs.get("candidate_id"):
            selected = db.execute("SELECT symbol FROM activity WHERE owner=? AND correlation_id=? AND module='M1' LIMIT 1",
                                  (owner, inputs["candidate_id"])).fetchone()
            symbol = selected[0] if selected else None
        if symbol and (not link or not link[1]):
            db.execute("UPDATE activity SET symbol=? WHERE owner=? AND correlation_id=? AND symbol IS NULL",
                       (symbol, owner, corr))
        db.execute("INSERT OR IGNORE INTO activity VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   (key, stamp, owner, corr, symbol, module, action, status, duration,
                    json.dumps(inputs), json.dumps(outputs), error))
        if action == "data_tool" and status == "ok":
            names = outputs.get("indicators", inputs.get("indicators", []))
            db.executemany("INSERT OR IGNORE INTO analysis_features VALUES (?,?,?,?)",
                           [(owner, corr, "indicator", name) for name in names])
        if action == "llm_call" and status == "ok":
            model = outputs.get("model") or inputs.get("model")
            if model:
                db.execute("INSERT OR IGNORE INTO analysis_features VALUES (?,?,?,?)",
                           (owner, corr, "model", model))
        if module == "M1":
            return
        entities = {corr}
        entities.update(outputs[k] for k in ("analysis_id", "decision_id", "position_id", "order_intent_id",
                                             "tradeai_order_id") if outputs.get(k))
        db.executemany("""INSERT INTO activity_links VALUES (?,?,?,?,?) ON CONFLICT(owner,entity)
            DO UPDATE SET seen=excluded.seen, symbol=coalesce(excluded.symbol,activity_links.symbol)""",
                       [(owner, entity, corr, symbol, stamp) for entity in entities])

@contextmanager
def standalone_recording():
    """CLI research has its own administrative namespace in the same event store."""
    from . import events

    try:
        from app.shared.config import settings
        from app.shared.database import database_url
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
