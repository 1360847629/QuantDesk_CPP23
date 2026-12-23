import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
import service as s


def auth(who):
    return {"Authorization":"Bearer "+who}


class Gateway(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        s.ROOT = Path(d.name)
        s.CONFIG = s.ROOT/"users.json"
        s.CONFIG.write_text(json.dumps({name:dict(sha256=hashlib.sha256(name.encode()).hexdigest(),
            role="auditor" if name=="audit" else "trader",key=name,secret="fake")
            for name in ("alice","bob","audit")}))
        self.api = TestClient(s.api)
        self.t = dict(id=str(uuid4()),symbol="SPY",qty=1,cents=30000)

    def post(self,who="alice"):
        return self.api.post("/orders",headers=auth(who),json=self.t)

    def test_access(self):
        self.assertIn(self.api.get("/orders").status_code,(401,403))
        self.assertEqual(self.post("unknown").status_code,401)
        self.assertEqual(self.post("audit").status_code,403)
        self.assertEqual(self.post().status_code,200)
        self.assertEqual(self.post("bob").status_code,409)
        self.assertEqual(self.api.get("/orders",headers=auth("bob")).json(),[])
        self.assertEqual(self.api.get("/audit",headers=auth("alice")).status_code,403)
        self.t.update(id=str(uuid4()),qty=4)
        self.assertEqual(self.post().status_code,409)
        self.t["side"]="sell"
        self.assertEqual(self.post().status_code,422)

    def test_takeover(self):
        with s.leader():
            with self.assertRaises(BlockingIOError):
                with s.leader():
                    self.fail()
        with s.leader():
            self.assertEqual(self.post().status_code,200)
            self.assertEqual(self.post().status_code,200)
            calls=[]
            def broker(req):
                self.assertEqual(req.url.host,"paper-api.alpaca.markets")
                calls.append(req.method)
                if req.method=="POST":
                    self.assertEqual(json.loads(req.content)["client_order_id"],self.t["id"])
                    raise httpx.ReadTimeout("simulated disconnect")
                self.assertEqual(req.url.params["client_order_id"],self.t["id"])
                return httpx.Response(200,json=dict(client_order_id=self.t["id"],status="filled",
                                                     filled_qty="1",filled_avg_price="299"))
            with httpx.Client(transport=httpx.MockTransport(broker)) as c:
                with self.assertRaises(httpx.ReadTimeout):
                    s.tick(c)
                with s.transaction() as db:
                    db.execute("UPDATE orders SET checked=0")
                s.tick(c)
                s.tick(c)
            self.assertEqual(calls,["POST","GET"])
            self.assertEqual(self.api.get("/orders",headers=auth("alice")).json()[0]["status"],"filled")
            self.assertEqual(self.api.get("/health",headers=auth("alice")).status_code,200)

    def test_remote_cancel(self):
        self.post()
        path = "/orders/"+self.t["id"]
        broker_id = str(uuid4())
        methods = []
        def broker(req):
            methods.append(req.method)
            if req.method=="DELETE":
                self.assertEqual(req.url.path,"/v2/orders/"+broker_id)
                return httpx.Response(204)
            return httpx.Response(200,json=dict(id=broker_id,client_order_id=self.t["id"],
                filled_qty="0",status="canceled" if "DELETE" in methods else "new"))
        with httpx.Client(transport=httpx.MockTransport(broker)) as c:
            s.tick(c)
            self.assertEqual(self.api.delete(path,headers=auth("bob")).status_code,404)
            self.assertTrue(self.api.delete(path,headers=auth("alice")).json()["cancel"])
            for _ in range(2):
                with s.transaction() as db:
                    db.execute("UPDATE orders SET checked=0")
                s.tick(c)
            self.assertEqual(methods,["POST","GET","DELETE","GET"])
            self.assertEqual(self.api.get("/orders",headers=auth("alice")).json()[0]["status"],"canceled")

    def test_controls(self):
        self.post()
        self.api.post("/halt",headers=auth("alice"))
        self.t["id"]=str(uuid4())
        self.assertEqual(self.post().status_code,409)
        self.assertEqual(self.api.get("/orders",headers=auth("alice")).json()[0]["status"],"canceled")
        self.assertEqual(self.post("bob").status_code,200)
        response = self.api.get("/audit",headers=auth("audit"))
        self.assertEqual(response.json(), {"verified":True})
        self.assertIn("no-store",response.headers["Cache-Control"])
        with s.transaction() as db:
            db.execute("UPDATE audit SET event='changed' WHERE seq=1")
        self.assertEqual(self.api.get("/audit",headers=auth("audit")).status_code,500)


if __name__=="__main__":
    unittest.main()
