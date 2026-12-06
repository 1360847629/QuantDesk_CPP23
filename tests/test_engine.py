"""Independent small-data oracle and rejection cases; no third-party packages."""
from pathlib import Path
import json,math,random,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
ENGINE=ROOT/'build'/('engine.exe' if __import__('os').name=='nt' else 'engine')
class EngineTests(unittest.TestCase):
 def execute(self,rows,fast=2,slow=4,fee=3,slip=2,ok=True):
  with tempfile.NamedTemporaryFile(mode='w',suffix='.csv',delete=False) as f:
   f.write('date,close\n');f.writelines(f'{d},{p}\n' for d,p in rows);f.flush()
  try:
   run=subprocess.run([str(ENGINE),f.name,str(fast),str(slow),'10000',str(fee),str(slip),'252'],text=True,capture_output=True)
  finally:Path(f.name).unlink(missing_ok=True)
  if not ok:self.assertNotEqual(run.returncode,0);return
  self.assertEqual(run.returncode,0,run.stderr);return json.loads(run.stdout)
 def oracle(self,prices,fast,slow,fee,slip):
  cash=10000.;units=0.;target=False;equities=[];fills=[];peak=10000.;maxdd=0.;fees=0.
  for i,p in enumerate(prices):
   if target and not units:
    fill=p*(1+slip/10000);units=cash/(fill*(1+fee/10000));cost=units*fill*fee/10000;cash=0;fees+=cost;fills.append((i,'BUY'))
   elif not target and units:
    fill=p*(1-slip/10000);cost=units*fill*fee/10000;cash=units*fill-cost;units=0;fees+=cost;fills.append((i,'SELL'))
   eq=cash+units*p;equities.append(eq);peak=max(peak,eq);maxdd=max(maxdd,(peak-eq)/peak)
   target=i+1>=slow and sum(prices[i-fast+1:i+1])/fast>sum(prices[i-slow+1:i+1])/slow
  return equities, fills, fees,maxdd
 def test_against_independent_oracle(self):
  rng=random.Random(19);prices=[round(100+rng.uniform(-15,15),4) for _ in range(240)]
  rows=[(f'{i:06}',p) for i,p in enumerate(prices)]
  for fast,slow in [(2,4),(7,30),(1,9)]:
   r=self.execute(rows,fast,slow);eq,fills,fees,dd=self.oracle(prices,fast,slow,3,2)
   for s,e in zip(r['samples'],eq):self.assertAlmostEqual(s['equity'],e,places=6)
   self.assertEqual(r['trades'],len(fills));self.assertAlmostEqual(r['fees'],fees,places=6);self.assertAlmostEqual(r['max_drawdown_pct'],dd*100,places=7)
   returns=[b/a-1 for a,b in zip(eq,eq[1:])];mean=sum(returns)/len(returns);sd=math.sqrt(sum((v-mean)**2 for v in returns)/(len(returns)-1))
   self.assertAlmostEqual(r['sharpe'],mean/sd*math.sqrt(252),places=7)
 def test_signal_fills_next_bar(self):
  r=self.execute([(f'{i:03}',p) for i,p in enumerate([1,2,3,4,5,6])],1,2,0,0)
  self.assertEqual(r['recent_trades'][0]['date'],'002')
  self.assertAlmostEqual(r['final_equity'],20000)
 def test_flat_prices(self):
  r=self.execute([(f'{i:03}',100) for i in range(10)])
  self.assertEqual(r['trades'],0);self.assertEqual(r['final_equity'],10000);self.assertEqual(r['sharpe'],0)
 def test_rejects_bad_prices(self):
  for price in ['nan','inf',0,-1,'2junk']:
   self.execute([('001',price)],ok=False)
 def test_rejects_duplicate_or_unsorted_dates(self):
  for rows in [[('b',1),('a',2)],[('a',1),('a',2)]]:self.execute(rows,ok=False)
 def test_rejects_bad_windows_and_short_data(self):
  self.execute([('001',2)],2,2,ok=False);self.execute([('001',2)],ok=False)
 def test_bounded_chart_and_ledger(self):
  rows=[(f'{i:06}',100+(i%7)) for i in range(10000)]
  r=self.execute(rows);self.assertLessEqual(len(r['samples']),2001);self.assertLessEqual(len(r['recent_trades']),200);self.assertEqual(r['samples'][-1]['date'],'009999')
if __name__=='__main__':unittest.main()
