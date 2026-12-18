import time,unittest
from unittest.mock import patch
import moomoo_web as m

class Web(unittest.TestCase):
    @patch.object(m,"post")
    def test_auth(self,p):
        for scope in ("quote:read","quote:read trade:write"):
            s={}
            p.return_value={"client_id":"example"}
            self.assertIn("quote%3Aread",m.start(s))
            with self.assertRaises(ValueError):m.finish(s,{"state":["wrong"],"code":["c"]})
            args={"state":[s["state"]],"code":["c"]}
            p.return_value={"scope":scope,"access_token":"test","expires_in":7200}
            if scope=="quote:read":
                m.finish(s,args)
                self.assertEqual(s["token"],"test")
            else:
                with self.assertRaises(ValueError):m.finish(s,args)
                self.assertFalse(s)

    def test_depth(self):
        b=dict(exchange="NASDAQ",exchange_data_time_ms=int(time.time()*1000),bid_flag=1,ask_flag=1,
               bid_list=[dict(price=p,volume=10) for p in (10,9)],
               ask_list=[dict(price=p,volume=20) for p in (11,12)])
        def view():
            return m.depth({"data":[dict(code="US.AAPL",books=[b])]},"US.AAPL")
        self.assertIn("-33.3%",view())
        b["bid_list"].pop()
        self.assertNotIn("<table>",view())
        b["exchange_data_time_ms"]=0
        self.assertIn("stale",view())

class Form(unittest.TestCase):
    def test_connect_origin(self):
        import threading, http.client
        server=m.HTTPServer(("127.0.0.1",0),m.Handler)
        server.sid=None
        server.session={}
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port=server.server_port
        with patch.object(m,"ORIGIN",f"http://localhost:{port}"),patch.object(m,"start",return_value="/") as start:
            def request(method,path,cookie="",body="",site="same-origin"):
                c=http.client.HTTPConnection("127.0.0.1",port,timeout=3)
                c.request(method,path,body,headers={"Origin":"http://localhost:8766",
                    "Content-Type":"application/x-www-form-urlencoded","Cookie":cookie,"Sec-Fetch-Site":site})
                r=c.getresponse()
                page=r.read().decode()
                c.close()
                return r,page
            r,page=request("GET","/")
            cookie=r.getheader("Set-Cookie").split(";")[0]
            body="csrf="+m.re.search('name="csrf" value="([a-f0-9]+)"',page)[1]
            for args in [(cookie,""),("",body),(cookie,body,"cross-site"),(cookie+"x",body)]:
                self.assertEqual(request("POST","/connect",*args)[0].status,403)
            self.assertEqual(request("POST","/disconnect",cookie,body)[0].status,403)
            self.assertEqual(request("POST","/connect",cookie,body)[0].status,303)
            start.assert_called_once()
