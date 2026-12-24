import datetime as dt
import unittest
from stock_daily import MARKET, STOCKS, TREND, DIP, candidates
from stock_replay_daily import replay, sessions, sale


def fixture(count=260):
    day = dt.date(2018,1,1)
    days = []
    while len(days)<count:
        if day.weekday()<5:
            days.append(day.isoformat())
        day += dt.timedelta(days=1)
    bars = {k:{d:[100+i,100+i] for i,d in enumerate(days)} for k in (MARKET,)+STOCKS}
    return days,bars


class EquityStudy(unittest.TestCase):
    def test_rules_and_market_filter(self):
        series = {s:list(range(100,300)) for s in STOCKS+(MARKET,)}
        series["AMD"][-3:] = [293,288,280]
        self.assertEqual(candidates(series,DIP),["AMD"])
        self.assertNotIn("AMD",candidates(series,TREND))
        series[MARKET][-1] = 100
        for r in (TREND,DIP):
            self.assertFalse(candidates(series,r))

    def test_next_open_and_no_future_information(self):
        days,bars = fixture()
        symbols=[]
        for future in (10,500):
            audit=[]
            bars["AAPL"][days[200]]=[300,future]
            replay(bars,begin=days[200],audit=audit)
            self.assertEqual(audit[0][:5],(days[200],TREND,"AAPL","buy",300))
            symbols.append(audit[0])
        self.assertEqual(*symbols)

    def test_flat_market(self):
        days,bars=fixture()
        bars[MARKET]={d:[100,100] for d in days}
        self.assertEqual(replay(bars,begin=days[200])["net"],0)

    def test_session_validation(self):
        days,bars=fixture()
        del bars["AAPL"][days[-1]]
        with self.assertRaises(ValueError):
            sessions(bars)

    def test_missing_warmup(self):
        days,bars=fixture()
        with self.assertRaises(ValueError):
            replay(bars,begin=days[199])

    def test_loss_capacity_and_no_replenishment(self):
        days,bars=fixture(400)
        for i in range(200,400):
            bars["AAPL"][days[i]][0]=1000000 if i%2==0 else 100+i
        audit=[]
        result=replay(bars,begin=days[200],audit=audit)
        self.assertEqual(result["net"],sum(e[-1] for e in audit if e[3]=="sell"))
        self.assertTrue(all(0<e[-1]<=997 for e in audit if e[3]=="buy"))
        self.assertLessEqual(result["gross_losses"][TREND],2500)
        self.assertGreater(result["gross_losses"][TREND],2300)

    def test_large_exit_split(self):
        proceeds,fees=sale(dict(qty="1",basis=997),60,5)
        self.assertTrue(5900<proceeds<6000 and fees>0)
