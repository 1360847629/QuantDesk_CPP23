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
