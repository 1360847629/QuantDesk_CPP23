"""From repository root: python scripts/compare_hft.py > web/comparison.json"""
import json, math, platform, statistics, subprocess, tempfile, time
from pathlib import Path

rows = [(1+i%997, 1+(i*13)%991) for i in range(250000)]
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp)/'signal'
    subprocess.run(['g++','-std=c++23','-O3','src/imbalance.cpp','-o',binary],check=True)
    result = subprocess.check_output([binary],text=True,input=''.join(f'{b} {a}\n' for b,a in rows))
    *checks, native = map(float,result.split())
times = []
for _ in range(10):
    start = time.perf_counter()
    total = sum((b-a)/(b+a) for b,a in rows)
    times.append(time.perf_counter()-start)
    assert all(math.isclose(total,c,abs_tol=1e-9) for c in checks)
print(json.dumps(dict(rows=len(rows),cpp_ms=native*1000,python_ms=statistics.median(times[1:])*1000,
    python=platform.python_version(),gcc=subprocess.check_output(['g++','-dumpfullversion'],text=True).strip(),
    machine=platform.machine(),checksum=total)))
