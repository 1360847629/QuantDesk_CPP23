import unittest
from datetime import datetime,timezone
from uuid import uuid4
from unittest.mock import Mock
import controls as c


class Tests(unittest.TestCase):
    def setUp(self):
        self.account=dict(status="ACTIVE",currency="USD",equity="100000",last_equity="100000",cash="100000")
        self.positions=[]
        self.orders=[]
        self.ticket=dict(action="new",symbol="SPY",side="buy",qty=2,limit=500)
        self.t=datetime.now(timezone.utc).isoformat()

    def read(self,path,**kw):
        if path=="/v2/account":return self.account
        if path=="/v2/positions":return self.positions
        if path.startswith("/v2/orders?"):return self.orders
        if path.startswith("/v2/orders/"):return self.orders[0]
        return dict(quotes=dict(SPY=dict(ap=500,bp=499,t=self.t)))

    def plan(self):
        return c.plan(**self.ticket,read=self.read)

    def test_caps(self):
        self.assertEqual(self.plan()[0],"POST")
        self.ticket["qty"]=3
        with self.assertRaisesRegex(ValueError,"1,000"):self.plan()
        self.ticket["qty"]=2
        self.account["cash"]="95999"
        with self.assertRaisesRegex(ValueError,"Cash reserve"):self.plan()
        self.account["cash"]="100000"
        self.positions=[dict(symbol="AAPL",market_value="3800",qty="10")]
        self.orders=[dict(symbol="QQQ",side="buy",qty=2,filled_qty=1,type="limit",limit_price=201)]
        with self.assertRaisesRegex(ValueError,"Exposure cap"):self.plan()
        self.orders[0]["limit_price"]=200
        self.plan()

    def test_stop(self):
        self.account["equity"]="99900"
        with self.assertRaisesRegex(ValueError,"Daily loss"):self.plan()
        self.ticket["side"]="sell"
        with self.assertRaisesRegex(ValueError,"holdings"):self.plan()
        self.positions=[dict(symbol="SPY",qty=2,market_value=1000)]
        self.plan()
        self.t="2000-01-01T00:00:00Z"
        with self.assertRaisesRegex(ValueError,"stale"):self.plan()

    def test_management(self):
        output=Mock()
        uid=str(uuid4())
        with self.assertRaises(PermissionError):
            c.execute(self.ticket,uid,read=self.read,write=output)
        output.assert_not_called()
        self.orders=[dict(symbol="SPY",status="new",id=uid,type="limit",qty=1,limit_price=499,filled_qty=0,side="buy")]
        with self.assertRaisesRegex(ValueError,"Another order"):self.plan()
        for action,method in [("replace","PATCH"),("cancel","DELETE")]:
            self.ticket.update(action=action,oid=uid)
            c.execute(self.ticket,str(uuid4()),enabled=True,read=self.read,write=output)
            self.assertEqual(output.call_args.kwargs["method"],method)

    def test_mock_sides(self):
        transport=Mock()
        for side in ("buy","sell"):
            self.ticket["side"]=side
            self.positions=[dict(symbol="SPY",qty=2,market_value="1000")]
            uid=str(uuid4())
            c.execute(self.ticket,uid,enabled=True,read=self.read,write=transport)
            transport.assert_called_with("/v2/orders",method="POST",payload=dict(qty="2",
                limit_price="500.00",symbol="SPY",side=side,type="limit",time_in_force="day",client_order_id=uid))

    def test_new_account(self):
        import panels
        from dashboard import table,money
        from unittest.mock import patch
        def data(path,**kw):
            if "history" in path:return {"equity":[None,0,100000]}
            raise ValueError()
        with patch.object(c,"request",side_effect=data):
            self.assertIn("above zero · 1",panels.research([],{},table,money))

    def test_research(self):
        n,dd,s=c.performance(dict(equity=[0,100,110,99]))
        self.assertAlmostEqual(dd,-10)
        self.assertAlmostEqual(s,0)
        self.assertIsNone(c.performance(dict(equity=[100,100,100]))[2])
        bars={k:[dict(t=f"2025-01-{i:02d}",c=100+i) for i in range(1,24)] for k in c.SYMBOLS}
        day,rows=c.signals(bars)
        self.assertEqual(len(rows),11)
        self.assertEqual(rows[0][-1],"Long")
        self.assertEqual(rows[-1][-1],"Neutral")


if __name__=="__main__":
    unittest.main()
