"""Hold an OS-released SQLite lock for the lifetime of a paper worker."""
from contextlib import contextmanager
import sqlite3


@contextmanager
def single_worker(path):
    lock = sqlite3.connect(str(path)+".worker.sqlite3", timeout=0)
    try:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            raise RuntimeError("Paper ledger already in use. Run a single TradeX worker.") from exc
        yield
    finally:
        lock.close()
