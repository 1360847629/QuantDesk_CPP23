"""Deterministic synthetic prices, explicitly not historical market data."""
import argparse, datetime, math, random
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--rows',type=int,default=2500);p.add_argument('--output',default='data/demo.csv');a=p.parse_args()
r=random.Random(42);price=100.;start=datetime.datetime(2020,1,1)
Path(a.output).parent.mkdir(parents=True,exist_ok=True)
with open(a.output,'w') as f:
 f.write('date,close\n')
 for i in range(a.rows):
  price*=math.exp(.00008-.001*math.log(price/100)+.001*math.sin(i/95)+r.gauss(0,.006))
  f.write(f'{(start+datetime.timedelta(minutes=i)).isoformat()},{price:.6f}\n')
print(f'Generated {a.rows:,} synthetic minute observations at {a.output}')
