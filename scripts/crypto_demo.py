"""Generate a reproducible synthetic spot-crypto minute series, including weekends."""
from datetime import datetime, timedelta
from pathlib import Path
import math
import random

rng = random.Random(87)
start = datetime(2026, 1, 2, 12)
price = 40000
path = Path(__file__).resolve().parents[1] / 'data' / 'crypto.csv'
with path.open('w') as file:
    file.write('date,close\n')
    for minute in range(2500):
        price *= math.exp(0.0003 * math.sin(minute / 100) + rng.gauss(0, 0.002))
        file.write(f'{(start + timedelta(minutes=minute)).isoformat()},{price:.6f}\n')
