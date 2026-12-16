"""Static reports use only the public 253-session adjusted price panel."""
import json
import sys
from pathlib import Path
import numpy as np
import xlsxwriter
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor


def forecast(p):
    # Each row uses data through close t. Labels are returns t -> t+1.
    features=[]
    for i in range(21,len(p)):
        hist=p[i-21:i+1]
        daily=hist[1:]/hist[:-1]-1
        features.append(np.r_[daily[-1],hist[-1]/hist[-6]-1,
                              hist[-1]/hist[-21]-1,daily.std(axis=0)])
    x=np.array(features)
    y=p[22:,0]/p[21:-1,0]-1
    def predict(i):
        a=x[:i]
        scale=np.maximum(a.std(axis=0),1e-9)
        z=(a-a.mean(axis=0))/scale
        b=np.linalg.solve(z.T@z+10*np.eye(z.shape[1]),z.T@(y[:i]-y[:i].mean()))
        return float(y[:i].mean()+((x[i]-a.mean(axis=0))/scale)@b)
    preds=np.array([predict(i) for i in range(len(y)-60,len(y))])
    actual=y[-60:]
    return dict(next_return=predict(len(y)),mae=float(abs(preds-actual).mean()),
                baseline=float(abs(actual).mean()),hit=float(((preds>0)==(actual>0)).mean()))


def build(folder):
    panel=json.loads((folder/'desk.json').read_text())['sample']
    dates=[x[0] for x in panel['rows']]
    p=np.array([x[1:] for x in panel['rows']],dtype=float)
    assert p.shape==(253,5) and panel['symbols'][0]=='SPY' and np.all(p>0)
    r=(p[1:]/p[:-1]-1).mean(axis=1)
    nav=np.r_[100000,100000*np.cumprod(1+r)]
    dd=nav/np.maximum.accumulate(nav)-1
    sharpe=float(r.mean()/r.std(ddof=1)*np.sqrt(252)) if r.std(ddof=1)>0 else None
    model=forecast(p)
    result=dict(asof=dates[-1],nav=float(nav[-1]),drawdown=float(dd.min()),sharpe=sharpe,**model)
    (folder/'outlook.json').write_text(json.dumps(result,allow_nan=False))
    with xlsxwriter.Workbook(str(folder/'portfolio.xlsx')) as book:
        sheet=book.add_worksheet("Portfolio")
        sheet.freeze_panes(1,1)
        sheet.set_column(0,8,17)
        header=book.add_format(dict(bold=True,bg_color="#142638",font_color="#70ECCC"))
        money=book.add_format({"num_format":"#,##0.00"})
        pct=book.add_format({"num_format":"0.00%"})
        sheet.write_row(0,0,["Session",*panel["symbols"],"Gross return","Model USD","Drawdown"],header)
        for i,date in enumerate(dates):
            n=i+2
            sheet.write(i+1,0,date)
            sheet.write_row(i+1,1,p[i].tolist(),money)
            if i:
                sheet.write_formula(i+1,6,"=AVERAGE("+",".join(f"{k}{n}/{k}{n-1}-1" for k in "BCDEF")+")",pct,float(r[i-1]))
                sheet.write_formula(i+1,7,f"=H{n-1}*(1+G{n})",money,float(nav[i]))
            else:sheet.write(1,7,100000,money)
            sheet.write_formula(i+1,8,f"=H{n}/MAX(H$2:H{n})-1",pct,float(dd[i]))
        summary=book.add_worksheet("Summary")
        summary.activate()
        summary.set_column(0,1,32)
        summary.write_row(0,0,["QuantDesk | Model portfolio",dates[-1]],header)
        summary.write(1,0,"Ending USD")
        summary.write_formula(1,1,"=Portfolio!H254",money,float(nav[-1]))
        summary.write(2,0,"Maximum drawdown")
        summary.write_formula(2,1,"=MIN(Portfolio!I2:I254)",pct,float(dd.min()))
        summary.write(3,0,"Historical simulation. Equal daily weights, adjusted closes, no costs.")
        chart=book.add_chart({"type":"line"})
        chart.add_series({"values":"=Portfolio!$H$2:$H$254","categories":"=Portfolio!$A$2:$A$254","name":"Model USD"})
        summary.insert_chart("A6",chart)
    pdf=Canvas(str(folder/"portfolio.pdf"),pagesize=(612,792))
    pdf.setFillColor(HexColor("#091321"));pdf.rect(0,0,612,792,fill=1,stroke=0)
    def label(y,text,size=12,color="#C2D7EA"):
        pdf.setFillColor(HexColor(color));pdf.setFont("Helvetica",size);pdf.drawString(44,y,text)
    label(735,"QUANTDESK    /    HISTORICAL SIMULATION",11,"#60E2C3")
    label(680,"Model portfolio",30,"#FFFFFF")
    label(652,f"{dates[0]}  -  {dates[-1]}     |     252 sessions     |     USD")
    label(594,f"Ending value   ${nav[-1]:,.2f}      Return   {nav[-1]/100000-1:+.2%}",18,"#60E2C3")
    label(562,f"Max drawdown   {min(dd):.2%}       Volatility   {r.std(ddof=1)*np.sqrt(252):.2%}       Sharpe   {round(sharpe,2) if sharpe is not None else 'n/a'}")
    label(511,"Daily model value (USD)")
    scale=max(float(np.ptp(nav)),.01)
    for j in range(5):
        y=300+45*j
        pdf.setStrokeColor(HexColor("#27435B"));pdf.line(110,y,566,y)
        label(y-3,f"{min(nav)+scale*j/4:,.0f}",10)
    line=pdf.beginPath()
    for i,v in enumerate(nav):
        (line.lineTo if i else line.moveTo)(110+456*i/252,300+180*(v-min(nav))/scale)
    pdf.setStrokeColor(HexColor("#60E2C3"));pdf.setLineWidth(1.5);pdf.drawPath(line)
    label(260,"    /    ".join(panel["symbols"]),14)
    label(205,"Method",16,"#FFFFFF")
    label(180,"Equal weights reset daily. Initial capital $100,000. Yahoo Finance adjusted closes.",11)
    label(160,"Gross returns exclude trading costs and taxes. Fixed universe. Zero risk-free rate.",11)
    label(140,"Annualization uses 252 sessions. Historical performance is hypothetical.",11)
    pdf.save()


if __name__=="__main__":build(Path(sys.argv[1]))
