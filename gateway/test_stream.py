from datetime import datetime,timezone
import os
import unittest
from stream import Collector,DDL,flush


def quote(i,price=100):
    return dict(T="q",S="SPY",bp=price,ap=price+.01,bs=1,**{"as":2},
                t=datetime.fromtimestamp(1800000000+i,timezone.utc).isoformat())


class Capture(unittest.TestCase):
    def test_next_quote(self):
        for enabled in [False,True]:
            c=Collector(enabled)
            for i in range(21):c.accept(quote(i,100+i),1800000000+i)
            self.assertEqual(len(c.fills),0)
            c.accept(quote(21,121),1800000021)
            self.assertEqual(len(c.fills),int(enabled))
            if enabled:
                self.assertEqual(c.fills[0][5],121.01)
                c.reset()
                self.assertAlmostEqual(c.nav(),99999.99)
                self.assertFalse(c.pending)

    def test_validation(self):
        c=Collector()
        for m in (quote(1),quote(1),quote(0),quote(3,-2)):
            c.accept(m,1800000007)
        self.assertEqual((c.count,c.duplicates,c.invalid),(2,1,1))
        self.assertFalse(c.quotes)

    @unittest.skipUnless(os.getenv("QD_TEST_DB"),"Requires disposable PostgreSQL")
    def test_storage(self):
        import psycopg
        c=Collector(True)
        rows=[c.accept(quote(i,100+i),1800000000+i) for i in range(22)]
        with psycopg.connect(os.environ["QD_TEST_DB"],autocommit=True) as db:
            db.execute(DDL)
            for _ in range(2):flush(db,rows.copy(),c,0)
            self.assertEqual(db.execute("select count(*) from qd_ticks").fetchone()[0],22)
            self.assertEqual(db.execute("select count(*) from qd_fills").fetchone()[0],1)


if __name__=="__main__":unittest.main()
