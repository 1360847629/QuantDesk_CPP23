import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from research.paper_v39_reconcile import preview

class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a, self.b = [Path(self.tmp.name)/n for n in ("a.db","b.db")]

    def make(self, path, cash=980, positions=None, trade=1):
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE state(data TEXT)")
            db.execute("INSERT INTO state VALUES (?)", (json.dumps(dict(cash=cash,equity=cash,pnl=cash-1000,positions=positions or {})),))
            db.execute("CREATE TABLE trades(id INTEGER)")
            db.execute("INSERT INTO trades VALUES (?)", (trade,))

    def test_preview_never_authorizes(self):
        self.make(self.a)
        self.make(self.b, trade=2)
        before = [p.read_bytes() for p in (self.a,self.b)]
        result = preview(self.a,self.b)
        self.assertTrue(result["arithmetic_consistent"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["provenance_verified"])
        self.assertEqual(before,[p.read_bytes() for p in (self.a,self.b)])

    def test_duplicate(self):
        self.make(self.a)
        self.make(self.b)
        with self.assertRaises(ValueError):
            preview(self.a,self.b)

    def test_open_positions(self):
        self.make(self.a,positions={"BTC":1})
        self.make(self.b,trade=2)
        with self.assertRaises(ValueError):
            preview(self.a,self.b)

    def test_exhausted(self):
        self.make(self.a,cash=400)
        self.make(self.b,cash=400,trade=2)
        with self.assertRaises(ValueError):
            preview(self.a,self.b)

    def test_same_file(self):
        self.make(self.a)
        with self.assertRaises(ValueError):
            preview(self.a,self.a)
