"""Read-only preflight for an existing shared paper ledger; never initializes funds."""
import json
import math
import sqlite3
from pathlib import Path

def verify_existing_ledger(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError("existing ledger required")
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        db.execute("PRAGMA query_only=ON")
        rows = db.execute("SELECT data FROM state WHERE id=1").fetchall()
        if len(rows) != 1:
            raise ValueError("missing account state")
        state = json.loads(rows[0][0])
        for key in ("cash", "equity", "realized", "fees", "pnl"):
            value = state[key]
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError("invalid account state")
        if state["cash"] < 0 or state["fees"] < 0:
            raise ValueError("invalid cash or fees")
        if not isinstance(state["positions"], dict):
            raise ValueError("invalid positions")
        if abs(state["equity"] - 1000 - state["pnl"]) > 0.01:
            raise ValueError("inconsistent capital baseline")
        db.execute("SELECT COUNT(*) FROM trades").fetchone()
        # Structural checks do not establish provenance or authorize execution.
        return {"structural_check": True, "execution_authorized": False}
    finally:
        db.close()
