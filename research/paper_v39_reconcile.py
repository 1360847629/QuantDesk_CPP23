"""Offline reconciliation preview; never authorizes execution or modifies ledgers."""
import sqlite3
import json
import math
from pathlib import Path

def preview(first, second):
    paths = [Path(p).resolve(strict=True) for p in (first, second)]
    if paths[0] == paths[1]:
        raise ValueError("distinct ledgers required")
    states, records = [], []
    for path in paths:
        with sqlite3.connect(path.as_uri()+"?mode=ro", uri=True) as db:
            db.execute("BEGIN")
            rows = db.execute("SELECT data FROM state").fetchall()
            if len(rows) != 1:
                raise ValueError("invalid state")
            s = json.loads(rows[0][0])
            if s["positions"]:
                raise ValueError("open positions")
            if not all(math.isfinite(s[k]) for k in ("cash","equity","pnl")):
                raise ValueError("invalid accounting")
            if abs(s["cash"]-s["equity"]) >= .01 or abs(s["equity"]-1000-s["pnl"]) >= .01:
                raise ValueError("inconsistent accounting")
            states.append(s)
            records.append(set(db.execute("SELECT * FROM trades")))
    if records[0] & records[1]:
        raise ValueError("overlapping records")
    cash = sum(s["cash"] for s in states)-1000
    if cash < 0:
        raise ValueError("capital exhausted")
    return {"arithmetic_consistent": True, "provenance_verified": False,
            "execution_authorized": False}
