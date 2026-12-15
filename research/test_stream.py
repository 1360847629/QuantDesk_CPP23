import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

def check(sym):
    msg=json.loads(subprocess.check_output(['./stream',sym,'once'],timeout=35))
    assert msg['product']==sym+'-USD' and msg['updates']>0
    rows=msg['rows']
    assert len(rows)==20
    assert all(0<b<a and min(bq,aq)>0 for b,bq,a,aq in rows)
    assert all(x[0]>y[0] and x[2]<y[2] for x,y in zip(rows,rows[1:]))
    print('VALIDATED native C++',sym,msg['time'],len(rows),'levels')
with ThreadPoolExecutor(2) as pool:
    list(pool.map(check,['BTC','ETH']))
