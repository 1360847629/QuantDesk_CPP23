"""Offline baseline, no production ledger access."""
import json
import sys
from pathlib import Path
from research import v3

def main():
    p=Path(sys.argv[1])
    data={a:v3.load(p/(a+".json")) for a in ("BTC","ETH")}
    common=sorted(set(data["BTC"])&set(data["ETH"]))
    runs=[]
    start=0
    for i,t in enumerate(common):
        if i and t-common[i-1]!=60: start=i
        if i-start>=21: runs.append(t)
    # Separate chronological evaluation windows; no parameter tuning.
    split=common[0]+int((common[-1]-common[0])*.7)
    result={}
    for name,times in (("development",[t for t in runs if t<split]),("holdout",[t for t in runs if t>=split])):
        if not times: raise ValueError("Empty evaluation window")
        result[name]={"first":times[0],"last":times[-1],"decisions":len(times),"normal":v3.replay(data,times),"double_cost":v3.replay(data,times,2)}
    print(json.dumps(result,indent=2,allow_nan=False))
if __name__=="__main__": main()
