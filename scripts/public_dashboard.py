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
from app import calculate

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
html=template.replace('href="/terminal/"','href="./index.html"')
html=html.replace("const models=", "const snapshots="+json.dumps(records,allow_nan=False).replace("<",r"\u003c")+";\nconst models=")
start=html.index(" $('form').innerHTML")
end=html.index(" for(const [key,n]",start)
html=html[:start]+"""
 const {metrics,line,source,axis,ledger,params}=snapshots[name]
 const form=$('form')
 form.replaceChildren()
 params.forEach((value,i)=>{
  const label=document.createElement('label'),input=document.createElement('input')
  label.textContent=fields.split('|')[i]
  input.readOnly=true
  input.value=value
  label.append(input)
  form.append(label)
 })
 if(!params.length)form.textContent='Recorded exchange quote · USD'
 $('article').replaceChildren()
 $('#status').textContent=source
 $('details').open=false
 """+html[end:]
html=html[:html.index(' }catch(e)')]+"""}
$('form').onsubmit=e=>e.preventDefault()
"""+html[html.index('for(const key of Object.keys(models))'):]
html=html.replace("select('BTC')","select('History')").replace("Single exchange snapshot.","Recorded exchange snapshot.")
html=html[:html.index("<footer>")]+"""<footer>Recorded analytics · Use the chart slider to inspect results. For editable scenarios, open the <a href="./index.html">backtest terminal</a> or <a href="https://github.com/1360847629/QuantDesk_CPP23/tree/research/quantdesk-lab">Python and C++ project</a>.</footer>"""+html[html.index("</footer>")+9:]
(root/"dist/analytics.html").write_text(html)
