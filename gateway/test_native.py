from pathlib import Path
from threading import Thread
import unittest


@unittest.skipUnless(Path(__file__).with_name("ws_client.so").exists(),"Build native client")
class NativeTest(unittest.TestCase):
    def test_framing(self):
        from websockets.sync.server import serve
        from native_ws import Connection
        def handler(ws):
            if ws.recv()=="subscribe":
                ws.send(["quote","s"*50000])
                ws.send("trade")
        with serve(handler,"127.0.0.1",0,compression=None) as server:
            thread=Thread(target=server.serve_forever,daemon=True)
            thread.start()
            with Connection("ws://127.0.0.1:"+str(server.socket.getsockname()[1])) as ws:
                with self.assertRaises(TimeoutError):
                    ws.recv(.02)
                ws.send("subscribe")
                self.assertEqual(ws.recv(2),b"quote"+b"s"*50000)
                self.assertEqual(ws.recv(2),b"trade")
            server.shutdown()
            thread.join(2)
