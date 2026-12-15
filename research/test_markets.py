import math
import qd
from markets import walk,risk,simulate,demo,portfolio

def verify():
    n=1200
    p=[100+math.sin(i/8)*6+i/50 for i in range(n)]
    d=list(range(n))
    v=[1000000]*n
    a=walk(d,p,v,p)
    b=walk(d,p[:900]+[x*1.4 for x in p[900:]],v,p)
    assert a['curve'][:197]==b['curve'][:197]
    assert all(t[1]<t[2] for t in a['folds'])
    assert all(x[3]+1==y[2] for x,y in zip(a['folds'],a['folds'][1:]))
    r=risk(p,p)
    assert abs(r['Beta']-1)<1e-8 and abs(r['Alpha %'])<1e-8 and r['Information ratio'] is None
    _,state,charges=simulate([1,1],[100,100000],{1:[False,True]},1,2,1,1,2,10,.04,(1000,0))
    assert state[1]==4 and abs(sum(charges[:3])-.002)<1e-9
    assert demo()['matches']==[(2,4,10001,2),(3,4,10001,3),(1,4,10002,2)]
    m=qd.Matcher()
    assert m.limit(True,1,110,2)==[]
    assert m.limit(False,2,109,3)==[(1,2,110,2)]
    assert m.limit(True,3,109,2)==[(2,3,109,1)]
    print('VALIDATED causality, walk-forward, beta, TCA, price-time priority')

if __name__=='__main__':
    verify()
