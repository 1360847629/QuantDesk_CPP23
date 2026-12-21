"""Read-only live probe; reports observed market data, not just connection."""
import concurrent.futures
import json
import subprocess
import sys

def probe(binary,venue):
    p=subprocess.Popen([binary,venue],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
    try:
        try: output,_=p.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            p.kill()
            output,_=p.communicate()
        count=0
        for line in output.splitlines():
            if not line.startswith(venue+" "): continue
            try: m=json.loads(line.split(" ",1)[1])
            except ValueError: continue
            if venue=="coinbase" and m.get("type")=="l2update" and m.get("changes"): count+=1
            elif venue=="kraken" and m.get("channel")=="book" and m.get("type")=="update" and m.get("data"): count+=1
            elif venue=="binanceus" and m.get("e")=="depthUpdate" and (m.get("b") or m.get("a")): count+=1
        return {"venue":venue,"observed_updates":count,"status":"observed" if count else "unverified"}
    finally:
        if p.poll() is None: p.kill();p.wait()

if __name__=="__main__":
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        results=list(pool.map(lambda v:probe(sys.argv[1],v),("coinbase","kraken","binanceus")))
    for r in results: print(json.dumps(r))
    sys.exit(0 if all(r["observed_updates"] for r in results) else 1)
