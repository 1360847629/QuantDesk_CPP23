from datetime import datetime,timezone
import os
import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch,Mock
import stream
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

    def test_session(self):
        replies=[[{"T":"success","msg":"connected"}],[{"T":"success","msg":"authenticated"}],
                 [{"T":"subscription","quotes":stream.NAMES,"trades":stream.NAMES},
                  dict(T="t",S="SPY",t=datetime.now(timezone.utc).isoformat(),p=100,s=5)]]
        with TemporaryDirectory() as folder, patch.object(stream,"ROOT",Path(folder)), \
            patch.dict(os.environ,{"QD_PAPER_KEY_ID":"dummy","QD_PAPER_SECRET_KEY":"mock"},clear=True), \
            patch("websockets.sync.client.connect") as connect:
            socket=connect.return_value.__enter__.return_value
            socket.recv.side_effect=[json.dumps(r) for r in replies]+[KeyboardInterrupt()]
            old=os.umask(0o077)
            try:
                with self.assertRaises(KeyboardInterrupt):
                    stream.run(False)
            finally:
                os.umask(old)
            self.assertEqual(connect.call_args.args[0],"wss://stream.data.alpaca.markets/v2/iex")
            self.assertEqual([json.loads(m.args[0])["action"] for m in socket.send.call_args_list],["auth","subscribe"])
            text=(Path(folder)/"stream.json").read_text()
            self.assertEqual(json.loads(text)["received"],1)
            self.assertNotIn("dummy",text)
            self.assertNotIn("mock",text)

    def test_socket_replay(self):
        from websockets.sync.server import serve
        from threading import Thread
        def provider(ws):
            ws.send('[{"T":"success","msg":"connected"}]')
            if json.loads(ws.recv(timeout=3))["action"]!="auth":return
            ws.send('[{"T":"success","msg":"authenticated"}]')
            sub=json.loads(ws.recv(timeout=3))
            ws.send(json.dumps([dict(T="subscription",quotes=sub["quotes"],trades=sub["trades"]),
                                quote(1),quote(2),quote(2)]))
        with serve(provider,"127.0.0.1",0) as srv, TemporaryDirectory() as folder:
            thread=Thread(target=srv.serve_forever,daemon=True)
            thread.start()
            try:
                with patch.object(stream,"ROOT",Path(folder)), \
                     patch.object(stream,"URL",f"ws://127.0.0.1:{srv.socket.getsockname()[1]}"), \
                     patch.dict(os.environ,{"QD_PAPER_KEY_ID":"fixture","QD_PAPER_SECRET_KEY":"fixture"},clear=True), \
                     patch.object(stream,"time",Mock(time=lambda:1800000003,time_ns=lambda:1,monotonic=__import__("time").monotonic,sleep=Mock(side_effect=KeyboardInterrupt))):
                    with self.assertRaises(KeyboardInterrupt):stream.collect(False)
                    doc=json.loads((Path(folder)/"stream.json").read_text())
                    self.assertEqual((doc["received"],doc["duplicates"],doc["errors"]),(2,1,1))
                    self.assertFalse(doc["connected"])
            finally:
                srv.shutdown()
                thread.join(3)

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
