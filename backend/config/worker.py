"""Single-host worker guard. The OS releases this lock on process exit."""
from contextlib import contextmanager
from pathlib import Path
import os


class LedgerBusy(RuntimeError):
    pass


@contextmanager
def single_worker(engine):
    if getattr(engine,"dialect",None) and engine.dialect.name == "postgresql":
        from config.settings import ROOT
        path = ROOT / "data" / "desk"
    else:
        path = engine.url.database if hasattr(engine,"url") else engine
    lockfile = Path(str(path)+".lock")
    lockfile.parent.mkdir(parents=True,exist_ok=True)
    with lockfile.open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise LedgerBusy("TradeX is already running. Stop the backend before restarting or importing.") from exc
        yield
