import json
from tempfile import TemporaryDirectory
from pathlib import Path
import duckdb
from warehouse import journal

with TemporaryDirectory() as tmp:
    db, src = Path(tmp)/'private.db', Path(tmp)/'test.json'
    e = dict(seq=0,at=1,id='a',kind='fill')
    src.write_text(json.dumps(dict(account='test',events=[e])))
    journal(db,src)
    journal(db,src)
    with duckdb.connect(str(db)) as c:
        assert c.sql('select count(*) from fills').fetchone()==(1,)
    e['at']=2
    src.write_text(json.dumps(dict(account='test',events=[e])))
    try:
        journal(db,src)
    except ValueError:
        pass
    else:
        raise AssertionError('conflicting replay accepted')

from warehouse import experiments
import numpy as np
rng = np.random.default_rng(71)
prices = np.exp(rng.normal(0,.01,(640,5)).cumsum(0))
before = experiments(prices,list(range(640)))
prices[before['start']:] *= np.linspace(1,3,640-before['start'])[:,None]
after = experiments(prices,list(range(640)))
assert len(before['runs'])==15
assert sum(x['selected'] for x in before['runs'])==5
assert any(x['holdout']!=y['holdout'] for x,y in zip(before['runs'],after['runs']))
for x,y in zip(before['runs'],after['runs']):
    assert (x['validation'],x['selected'])==(y['validation'],y['selected'])
