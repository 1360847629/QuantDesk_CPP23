"""Shared synchronous boundary around the existing native CLI."""
import json
import subprocess
import tempfile
import threading
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
ENGINE=ROOT/'build'/('engine.exe' if __import__('os').name=='nt' else 'engine')
GATE=threading.BoundedSemaphore(2)

LIMIT = 32*1024*1024


def execute(raw):
    if not GATE.acquire(blocking=False):
        return 429, {'error':'Two analyses already running; try again shortly'}
    tmp = None
    try:
        if not 0 < len(raw) <= LIMIT:
            return 413, {'error':'Request limit is 32 MiB; use the CLI for larger data'}
        body = json.loads(raw)
        if not isinstance(body,dict):
            raise ValueError('Expected a JSON object')
        csv=body.get('csv')
        asset = body.get('asset', 'stock')
        datasets = {'stock': 'demo.csv', 'crypto': 'crypto.csv'}
        if asset not in datasets:
            raise ValueError('Choose stock or crypto for a price backtest')
        path = ROOT / 'data' / datasets[asset]
        if csv is not None:
            if not isinstance(csv,str):raise ValueError('CSV must be text')
            with tempfile.NamedTemporaryFile(mode='w',suffix='.csv',delete=False) as f:tmp=Path(f.name);f.write(csv)
            path=tmp
        args=[str(ENGINE),str(path),str(int(body.get('fast',20))),str(int(body.get('slow',80))),str(float(body.get('capital',100000))),str(float(body.get('fee',2))),str(float(body.get('slippage',1))),str(float(body.get('periods',98280)))]
        args.append(str(body.get('strategy','crossover')))
        result=subprocess.run(args,capture_output=True,text=True,timeout=60)
        if result.returncode:raise ValueError(result.stderr.strip())
        return 200,json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        return 408,{'error':'Analysis exceeded 60 seconds; use the CLI'}
    except (ValueError,TypeError,OverflowError) as exc:
        return 400,{'error':str(exc)}
    except OSError:
        return 500,{'error':'C++ engine unavailable; build it using the README instructions'}
    finally:
        GATE.release()
        if tmp:
            tmp.unlink(missing_ok=True)
