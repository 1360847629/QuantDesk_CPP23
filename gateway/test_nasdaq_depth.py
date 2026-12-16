import tempfile,time,json,unittest
from pathlib import Path
from unittest.mock import patch
import panels, dashboard, nasdaq_depth as nd


class TestDepth(unittest.TestCase):
    def test_book(self):
        book=nd.Book()
        book.apply("R",0,"N",0,0)
        for i in range(30):
            book.apply("A",i,"B",(100-i)*10**9,10)
        book.apply("A",32,"B",100*10**9,7)
        book.apply("C",32,"B",100*10**9,2)
        self.assertEqual(book.rows("B")[0],["100",15])
        book.apply("M",32,"A",101*10**9,2)
        self.assertEqual(book.rows("A"),[["101",2]])
        self.assertEqual(len(book.rows("B")),30)
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"test.json"
            obj=dict(state="stream",ts=time.time()-20,symbol="MSFT",bids=book.rows("B"),asks=book.rows("A"))
            path.write_text(json.dumps(obj))
            self.assertIn("Stale",nd.panel(dashboard.table,panels.WATCH,path))
            obj["state"]="file"
            path.write_text(json.dumps(obj))
            self.assertIn("30 levels",nd.panel(dashboard.table,panels.WATCH,path))

    def test_watch(self):
        with patch.object(panels.c,"request",return_value={"quotes":{}}):
            page=panels.watch(dashboard.table,str)
            self.assertIn("0 of 12",page)
            self.assertIn("NVDA",page)
            self.assertNotIn("NVDA",panels.c.SYMBOLS)
