import os
import unittest
from unittest.mock import patch,Mock
import dashboard as d

account=dict(currency="USD",equity="100010",cash="99900",buying_power="200000",
             last_equity="100000",account_number="DO-NOT-SHOW")
positions=[dict(symbol="ABC",qty="1",avg_entry_price="100",current_price="110",
                market_value="110",unrealized_pl="10")]
orders=[dict(symbol="<script>",submitted_at="2026-01-01T10:00:00Z",qty="1",
             filled_qty="1",filled_avg_price="100",type="limit",side="buy",status="filled")]


class Portfolio(unittest.TestCase):
    def test_render(self):
        html=d.render(account,positions,orders)
        self.assertEqual(html.count("$10.00"),3)
        self.assertNotIn("DO-NOT-SHOW",html)
        self.assertNotIn("<script>",html)
        self.assertIn("No open positions",d.render(account,[],[]))

    @patch.dict(os.environ,{"QD_PAPER_KEY_ID":"a","QD_PAPER_SECRET_KEY":"b"})
    @patch("http.client.HTTPSConnection")
    def test_sandbox(self,conn):
        client=conn.return_value
        client.getresponse.side_effect=[Mock(status=200,read=lambda:b'{}') for _ in range(3)]
        d.snapshot()
        self.assertEqual(conn.call_args.args[0],"paper-api.alpaca.markets")
        self.assertEqual([c.args for c in client.request.call_args_list],
                         [("GET","/v2/account"),("GET","/v2/positions"),
                          ("GET","/v2/orders?status=all&limit=50&direction=desc")])
        client.getresponse.side_effect=[Mock(status=302)]
        with self.assertRaises(ValueError):
            d.snapshot()


class OwnerAccess(unittest.TestCase):
    def test_sign_in(self):
        import hashlib, threading, http.client, secrets
        password = secrets.token_hex(24)
        with d.HTTPServer(("127.0.0.1",0),d.Handler) as server, patch.object(d,"snapshot",return_value=(account,positions,orders)) as fetch:
            server.owner_digest = hashlib.sha256(password.encode()).digest()
            threading.Thread(target=server.serve_forever,daemon=True).start()
            def request(path,body=None,cookie=""):
                conn=http.client.HTTPConnection(*server.server_address,timeout=4)
                conn.request("POST" if body else "GET",path,body,{"Host":"localhost:8765","Cookie":cookie})
                r=conn.getresponse()
                self.assertIn("no-store",r.getheader("Cache-Control",""))
                data=r.read()
                conn.close()
                if r.status==401:
                    self.assertNotIn(b"100,010",data)
                return r
            try:
                for path in ["/","/quotes","/research","/preview"]:
                    self.assertEqual(request(path).status,401)
                self.assertEqual(request("/preview","qty=1").status,401)
                self.assertEqual(request("/login","password=wrong").status,401)
                fetch.assert_not_called()
                def login():
                    r=request("/login","password="+password)
                    self.assertEqual(r.status,303)
                    self.assertIn("HttpOnly",r.getheader("Set-Cookie"))
                    return r.getheader("Set-Cookie").split(";")[0]
                token=login()
                self.assertEqual(request("/",cookie=token).status,200)
                self.assertEqual(request("/logout","exit=1",token).status,303)
                self.assertEqual(request("/",cookie=token).status,401)
                token=login()
                server.expires=0
                self.assertEqual(request("/",cookie=token).status,401)
                fetch.assert_called_once()
            finally:
                server.shutdown()


if __name__=="__main__":
    unittest.main()
