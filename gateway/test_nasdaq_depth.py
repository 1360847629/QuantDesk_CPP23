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

    def test_multiple_sources(self):
        with tempfile.TemporaryDirectory() as d:
            paths={k:(name,Path(d)/k) for k,(name,_) in nd.VENUES.items()}
            with patch.object(nd,'VENUES',paths):
                for k,(_,path) in paths.items():
                    ts=time.time()-(25 if k=='XNYS.PILLAR' else 1)
                    path.write_text(json.dumps(dict(dataset=k,state='stream',symbol='AMD',ts=ts,
                                     bids=[["101",20],["100",18]],asks=[["102",12]])))
                html=nd.venues_panel(dashboard.table)
                self.assertEqual(html.count('Cumulative shares'),4)
                self.assertIn('Stale',html)
                self.assertIn('38',html)
                paths["ARCX.PILLAR"][1].write_text('bad json')
                self.assertIn('invalid snapshot hidden',nd.venues_panel(dashboard.table))
                self.assertFalse(nd.valid_symbol('<bad>'))
