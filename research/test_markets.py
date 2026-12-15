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

def advanced_checks():
    from advanced import fit,parse_daily
    import numpy as np
    m=qd.Matcher()
    m.limit(False,1,100,3)
    m.limit(False,2,100,2,'POST')
    m.amend(1,100,2)
    assert m.market(True,3,1)==[(1,3,100,1)]
    m.amend(1,100,3)
    assert m.limit(True,4,100,6,'FOK')==[] and m.remaining(2)==2
    assert m.limit(True,5,100,3,'FOK')==[(2,5,100,2),(1,5,100,1)]
    assert m.cancel(1)==2
    assert m.limit(False,6,90,2,'IOC')==[] and not m.remaining(6)
    m.limit(True,7,90,4)
    try:
        m.limit(False,8,89,1,'POST')
        raise AssertionError('Crossing post order accepted')
    except ValueError:
        pass
    m.limit(False,9,101,6)
    assert m.amend(9,90,6)==[(7,9,90,4)] and m.remaining(9)==2
    assert m.market(True,10,5)==[(9,10,90,2)] and not m.remaining(10)
    rng=np.random.default_rng(81)
    x=rng.normal(0,.01,(756,6))
    b=np.array([1.2,-.2,.1,.35,.4,.05])
    r=fit(x,x@b+.0002)
    assert np.allclose([a[1] for a in r['loadings']],b) and abs(r['Alpha %']-5.04)<1e-7
    assert abs(sum(a[2] for a in r['loadings'])+r['Residual share %']-100)<1e-6
    assert parse_daily('20240101, 1.5\n20240102,-99.99',1)=={'2024-01-01':[.015]}
    print('VALIDATED cancel, amend, market, post, IOC, FOK, factor recovery and variance reconciliation')

if __name__=='__main__':
    advanced_checks()
