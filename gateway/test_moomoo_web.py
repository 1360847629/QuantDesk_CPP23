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
