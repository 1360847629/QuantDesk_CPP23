import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from research.paper_v39_ledger import verify_existing_ledger

class LedgerTests(unittest.TestCase):
    def test_missing_database_never_created(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.sqlite"
            with self.assertRaises(FileNotFoundError):
                verify_existing_ledger(path)
            self.assertFalse(path.exists())

    def test_existing_account_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.sqlite"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE state(id INTEGER PRIMARY KEY, data TEXT)")
            db.execute("CREATE TABLE trades(id INTEGER)")
            state = dict(cash=980, equity=980, realized=-20, fees=1, pnl=-20, positions={})
            db.execute("INSERT INTO state VALUES(1,?)", (json.dumps(state),))
            db.commit()
            db.close()
            before = path.read_bytes()
            self.assertEqual(verify_existing_ledger(path), {"structural_check": True, "execution_authorized": False})
            self.assertEqual(path.read_bytes(), before)

    def test_invalid_baseline_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.sqlite"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE state(id INTEGER PRIMARY KEY, data TEXT)")
            db.execute("CREATE TABLE trades(id INTEGER)")
            db.execute("INSERT INTO state VALUES(1,?)", (json.dumps(dict(cash=100000,equity=100000,realized=0,fees=0,pnl=0,positions={})),))
            db.commit()
            db.close()
            with self.assertRaises(ValueError):
                verify_existing_ledger(path)
