"""Produce a portable, read-only recruiter demo from tested model outputs."""
import json
from pathlib import Path


def write_preview(records):
    html=Path(__file__).with_name("lab.html").read_text()
    begin=html.index(" const res=await fetch")
    end=html.index(" for(const [key,n]",begin)
    html=html[:begin]+"""
 const {metrics,line,source,axis,ledger}=snapshots[mode]
 $('#status').textContent='Recorded · '+source
 """+html[end:]
    html=html.replace("const models={","const snapshots="+json.dumps(records,allow_nan=False)+";\nconst models={")
    html=html.replace("Object.keys(models)","Object.keys(snapshots)")
    html=html.replace("request(false)\n}", """document.querySelectorAll('form input').forEach(n=>n.readOnly=true)
 document.querySelectorAll('form button').forEach(n=>n.remove())
 request(false)
}""")
    html=html.replace('<a href="/terminal/">Backtest terminal</a>',
        '<a href="https://github.com/1360847629/QuantDesk_CPP23/tree/research/quantdesk-lab">Source on GitHub</a>')
    html=html.replace("select('BTC')","select('Allocation')")
    html=html.replace("MARKET ANALYTICS","READ-ONLY PREVIEW")
    html=html[:html.index("<footer>")]+"<footer>Recorded analytics · Inspect each chart with the slider. Run the full application to change inputs.</footer>"+html[html.index("</footer>")+9:]
    html=html.replace('<a href="./markets.html">Markets &amp; risk</a>','')
    target=Path("QuantDesk-preview.html").resolve()
    target.write_text(html)
    return target
