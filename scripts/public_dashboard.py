"""Render public analytics from the reviewed native backend at build time."""
import json
import sys
import time
from pathlib import Path
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
lab = root / "reviewed" / "research"
sys.path.insert(0,str(lab))
from app import app
from fastapi.testclient import TestClient
import inspect
import ast
import market
import models
import zipfile
import xlsxwriter
client=TestClient(app)

def calculate(payload):
    r=client.post('/calculate',json=payload)
    if r.status_code!=200:
        raise ValueError(str(r.json()))
    return r.json()

template = (lab/"lab.html").read_text()
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page()
    page.set_content(template.split("<script>")[0])
    modes = page.evaluate("() => {"+template[template.index("const models="):template.index("const notes=")]+";return models}")
    browser.close()

records = {}
year = datetime.now(timezone.utc).year
for mode,(_,fields,seed) in modes.items():
    values = seed.split(";") if fields else []
    if mode=="Treasury":
        values=[str(year)]
    for attempt in range(3):
        try:
            result=calculate(dict(mode=mode,values=values))
            break
        except (OSError,ValueError):
            if attempt==2:
                raise
            if mode=="Treasury" and attempt==1:
                values=[str(year-1)]
            time.sleep(2)
    if mode=="BTC":
        result["source"]="Recorded · Coinbase BTC-USD · last trade "+result["source"].split("last trade ")[-1]
    result["params"]=values
    records[mode]=result
    print(mode, result["source"])

assert len(records["History"]["ledger"])==90
assert abs(records["Bonds"]["metrics"]["Price"]-100)<1e-8

dist=root/'dist'
api=dist/'api'
api.mkdir(exist_ok=True)
runtime=dist/'runtime'
runtime.mkdir(exist_ok=True)
with zipfile.ZipFile(runtime/'xlsx.zip','w',zipfile.ZIP_DEFLATED) as z:
    pkg=Path(xlsxwriter.__file__).parent
    for p in pkg.glob('*.py'):
        z.write(p,'xlsxwriter/'+p.name)
    z.write(pkg.parent/next(pkg.parent.glob('xlsxwriter-*.dist-info')).name/'METADATA','XlsxWriter-METADATA.txt')
    for p in pkg.parent.glob('xlsxwriter-*.dist-info/**/LICENSE*'):
        z.write(p,'XlsxWriter-LICENSE.txt')

# Reuse the same model definitions on the server and in the browser.
def definitions(path,names=None):
    src=path.read_text()
    nodes=ast.parse(src).body
    return '\n\n'.join(ast.get_source_segment(src,n) for n in nodes
                       if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and
                       (n.name in names if names else n.name!='treasury'))

code=(root/'scripts/portable.py').read_text()+'\n'+definitions(lab/'models.py')
code+='\n'+definitions(lab/'market.py',{'replay'})
code+='\nimport sys\nm=market=sys.modules[__name__]\n'
code+=definitions(lab/'app.py',{'calculate'})+'\n'
compile(code,'models.py','exec')
(runtime/'models.py.txt').write_text(code)

cutoff=int(time.time())//86400*86400
bars={p:market.candles(p,cutoff) for p in ('BTC-USD','ETH-USD')}
assert len(set(bars['BTC-USD']) & set(bars['ETH-USD']))>=241
years={}
for y in range(year-4,year+1):
    try:
        rows=list(models.treasury(y))
        if rows:
            years[str(y)]=max(rows,key=lambda row:datetime.strptime(row[0],'%m/%d/%Y'))
    except (ValueError,OSError) as exc:
        print('Missing Treasury year',y,str(exc))
default=records['Treasury']
years[str(default['inputs'][0])]=[default['source'].split(' · ')[-1],default['inputs'][1:]]
assert len(years)>=2
(api/'model-data.json').write_text(json.dumps(dict(years=years,bars=bars,ticker=records['BTC']),allow_nan=False))
(api/'analytics.json').write_text(json.dumps(records,allow_nan=False))

html=template.replace('href="/terminal/"','href="./index.html"')
html=html.replace('const models=', 'const snapshots='+json.dumps(records,allow_nan=False).replace('<',r'\u003c')+';\nconst models=')
html=html.replace("select('BTC')","select('History')").replace("Single exchange snapshot.","Recorded exchange snapshot.")
html=html.replace("Observation year · latest complete date","Available years · "+', '.join(sorted(years)))
html=html.replace("const [title,fields,seed]=models[name]", "const [title,fields]=models[name];const seed=snapshots[name].params.join(';')")
start=html.index(" $('#excel').onclick")
end=html.index(" for(const [key,n]",start)
html=html[:start]+(root/'scripts/interactive.js').read_text()+html[end:]
html=html[:html.index(' }catch(e)')]+"""}
$('form').onsubmit=e=>{e.preventDefault();recalculate()}
$('form').oninput=()=>{version++;clearResults();$('#status').textContent='Inputs changed · Calculate to refresh'}
"""+html[html.index('for(const key of Object.keys(models))'):]
html=html.replace('<section><form></form>', """<section><div style="min-width:0"><form></form>
<button type="button" id="cloud" hidden style="margin-top:10px">Calculate in cloud</button>
<p id="cloudInfo" hidden style="font-size:13px">Cloud sends these inputs to the public <a href="https://quantdeskcpp23-production.up.railway.app/docs" target="_blank" rel="noopener noreferrer">Railway API</a>. Use Calculate to keep them in this browser.</p>
<p id="engine" role="status" style="font:12px/1.6 monospace;color:#59e6c4;overflow-wrap:anywhere"></p></div>""")
assert 'id="cloud"' in html
html=html.replace("oninput=()=>{version++;", "oninput=()=>{cancelCloud();$('#engine').textContent='Ready';version++;")
html=html[:html.index('<footer>')]+"""<footer>Market snapshots update with the daily cloud build. Calculate and Excel run locally. Cloud requests fall back to this browser after 15 seconds or on failure. <a href="./api/analytics.json">Cloud results JSON</a> · <a href="./guide.html">Documentation</a> · <a href="./markets.html">Markets &amp; risk</a></footer>"""+html[html.index('</footer>')+9:]
(dist/'analytics.html').write_text(html)

# Publish only reviewed manuals and the generated interface definition.
import markdown
from html import escape
schema=app.openapi()
(api/'openapi.json').write_text(json.dumps(schema,indent=2))
manuals={'guide.html':lab/'README.md','windows.html':lab/'WINDOWS_WSL.md',
         'cloud.html':lab/'CODESPACES.md','terminal.html':lab.parent/'README.md'}
for name,source in manuals.items():
    body=markdown.markdown(source.read_text(),extensions=['fenced_code','tables','toc','sane_lists'])
    for target,path in manuals.items():
        relative=path.relative_to(source.parent,walk_up=True)
        body=body.replace('href="'+str(relative)+'"','href="'+target+'"')
    title=escape(source.read_text().splitlines()[0].lstrip('# '))
    routes=''.join(f'<li><code>{method.upper()} {path}</code> · {escape(op.get("summary",""))}</li>'
        for path,ops in schema['paths'].items() for method,op in ops.items())
    (dist/name).write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} | QuantDesk</title>
<style>body{{background:#09121e;color:#d8e4ef;font:17px/1.65 system-ui;max-width:880px;margin:auto;padding:24px;overflow-wrap:anywhere}}
a{{color:#68e8cd}}nav{{display:flex;flex-wrap:wrap;gap:8px 22px}}h1,h2{{line-height:1.2;margin-top:1.6em;color:white}}
pre,aside{{padding:16px;background:#112337;border-radius:8px;overflow:auto}}code{{color:#ffdb98}}table{{display:block;overflow:auto}}td,th{{padding:8px;border-bottom:1px solid #304558}}</style>
<nav><a href="./">QuantDesk</a><a href="analytics.html">Calculators</a><a href="markets.html">Markets &amp; risk</a>
<a href="guide.html">Models &amp; API</a><a href="terminal.html">Terminal</a><a href="windows.html">Windows</a><a href="cloud.html">Codespaces</a></nav>
<p>Developer documentation · Commands and server endpoints below use your own backend. The public dashboard runs in your browser.</p>
<aside><a href="api/analytics.json">Analytics snapshot</a> · <a href="api/model-data.json">Model inputs</a> · <a href="api/openapi.json">OpenAPI schema</a>
<details><summary>Local FastAPI routes</summary><ul>{routes}</ul></details></aside>
<main>{body}</main></html>""")
