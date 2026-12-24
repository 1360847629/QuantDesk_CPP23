"""Transaction boundary for offline integration; not a live execution engine."""
import sqlite3
from pathlib import Path
from contextlib import contextmanager

@contextmanager
def existing_account_transaction(path, *, offline=False):
    """Never create a database. Caller must stop other workers before migration."""
    if offline is not True:
        raise PermissionError("offline integration only")
    path = Path(path).resolve(strict=True)
    db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=15,
                         isolation_level=None)
    try:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT COUNT(*) FROM state WHERE id=1").fetchone()[0] != 1:
            raise ValueError("existing account required")
        db.execute("SELECT COUNT(*) FROM trades").fetchone()
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()
