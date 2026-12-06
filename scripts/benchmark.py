"""Benchmark sequential ingestion + analysis + JSON output, not exchange latency."""
import argparse,json,platform,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('csv');p.add_argument('--output',default='benchmark.json');a=p.parse_args()
start=time.perf_counter()
r=subprocess.run([str(ROOT/'build'/('engine.exe' if __import__('os').name=='nt' else 'engine')),a.csv,'20','80','100000','2','1','98280'],capture_output=True,text=True,check=True)
wall=time.perf_counter()-start;data=json.loads(r.stdout)
report={'platform':platform.platform(),'rows':data['rows'],'file_bytes':Path(a.csv).stat().st_size,'engine_seconds':data['seconds'],'wall_seconds':wall,'engine_rows_per_second':data['rows_per_second'],'chart_samples':len(data['samples']),'retained_fills':len(data['recent_trades']),'scope':'CSV parsing, simulation, metrics; synthetic single-instrument data; hot/cold cache not controlled; not live trading latency'}
try:
 import resource
 report['process_tree_peak_rss_kib_linux']=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
except ImportError:pass
Path(a.output).write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
