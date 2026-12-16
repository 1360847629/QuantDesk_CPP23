from brief import build,forecast,np,json,Path
from tempfile import TemporaryDirectory
import zipfile
p=np.ones((253,5))*100
p[-1,0]=50
assert forecast(p)["mae"]==.5/60
with TemporaryDirectory() as d:
    root=Path(d)
    panel=dict(symbols=["SPY","QQQ","AAPL","MSFT","TLT"],rows=[[str(i),*r] for i,r in enumerate(p)])
    (root/'desk.json').write_text(json.dumps(dict(sample=panel)))
    build(root)
    report=json.loads((root/'outlook.json').read_text())
    assert abs(report["nav"]-90000)<1e-6
    assert abs(report["drawdown"]+.1)<1e-9
    assert (root/"portfolio.pdf").read_bytes().startswith(b"%PDF")
    with zipfile.ZipFile(root/"portfolio.xlsx") as book:
        assert b"AVERAGE(" in book.read("xl/worksheets/sheet1.xml")
