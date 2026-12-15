import io
import json
from datetime import timezone
from urllib.request import Request, urlopen
import math
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import grpc
from google.protobuf.json_format import MessageToDict
from google.protobuf.struct_pb2 import Struct
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from openpyxl import Workbook
import lab_pb2_grpc as rpc
import models as m
import market
import routes
import qd

from fastapi import Request as HttpRequest
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from typing import Literal
import backtest_service as engine

app = FastAPI(title="QuantDesk Research", version="2.0")
routes.register(app)
app.mount("/terminal", StaticFiles(directory=engine.ROOT / "web", html=True), name="terminal")


class Calculation(BaseModel):
    mode: Literal["Bonds","Options","Curve","Treasury","BTC","Risk","Pairs","Execution","Allocation","POV","History"]
    values: list[str | float] = Field(default_factory=list, max_length=8)


@app.get("/api/health")
def health():
    ready = engine.ENGINE.is_file() and all(
        (engine.ROOT/"data"/name).is_file() for name in ("demo.csv","crypto.csv"))
    return JSONResponse({"analytics":qd.__name__, "backtest_ready":ready},
                        status_code=200 if ready else 503)


@app.post("/api/backtest", openapi_extra={"requestBody":{"required":True,"content":{
    "application/json":{"schema":{"type":"object"},"example":{
        "asset":"stock","strategy":"crossover","fast":20,"slow":80}}}}})
async def backtest(request: HttpRequest):
    """Use a synthetic stock/crypto demo or supply date,close text in csv."""
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>engine.LIMIT:
            return JSONResponse({"error":"Request limit is 32 MiB"},status_code=413)
        raw.extend(chunk)
    status, payload = await run_in_threadpool(engine.execute,raw)
    return JSONResponse(payload,status_code=status)



@app.get("/")
def home():
    return FileResponse(Path(__file__).with_name("lab.html"))


def calculate(data):
    mode = data["mode"]
    values = data.get("values",[])
    source = "Model inputs"
    axis = "Model output"
    def number(x):
        n = float(x)
        if not math.isfinite(n) or abs(n)>1e9:
            raise ValueError("Invalid numeric input")
        return n
    def vector(x):
        return [number(v) for v in str(x).split(",")]
    if mode=="History":
        if len(values)!=5:
            raise ValueError("Expected days, window, z threshold, fee and slippage")
        return dict(mode=mode,inputs=values,**market.replay(*map(number,values)))
    if mode=="BTC":
        req = Request("https://api.exchange.coinbase.com/products/BTC-USD/ticker",
                      headers={"User-Agent":"QuantDeskResearch/2"})
        with urlopen(req,timeout=6) as response:
            tick = json.loads(response.read(16000))
        bid,last,ask = [number(tick[key]) for key in ("bid","price","ask")]
        if not 0<bid<=ask or last<=0:
            raise ValueError("Invalid market snapshot")
        stamp = datetime.fromisoformat(tick["time"].replace("Z","+00:00"))
        age = (datetime.now(timezone.utc)-stamp).total_seconds()
        label = "Live snapshot" if 0<=age<=60 else "Historical / stale"
        source = f"{label} · Coinbase BTC-USD · last trade {stamp.isoformat()}"
        mid = (bid+ask)/2
        metrics = {"Bid":bid,"Ask":ask,"Mid":mid,"Last":last,"Spread bp":10000*(ask-bid)/mid}
        axis,line = "Bid / last trade / ask (USD)",[bid,last,ask]
        values = []
    elif mode=="Treasury":
        year = int(number(values[0]))
        if not 1990<=year<=datetime.now().year:
            raise ValueError("Invalid year")
        rows = list(m.treasury(year))
        if not rows:
            raise ValueError("No complete Treasury observations")
        date,rates = max(rows,key=lambda row:datetime.strptime(row[0],"%m/%d/%Y"))
        source = "Historical · US Treasury · "+date
        metrics,line = m.curve(rates)
        values = [year,*rates]
        axis = "Zero yield (%) · 0.5 to 30 years"
    elif mode=="Curve":
        metrics,line = m.curve(vector(values[0]))
        axis = "Zero yield (%) · 0.5 to 30 years"
    elif mode=="Bonds":
        c,y,t = map(number,values)
        if not t.is_integer() or not 1<=t<=100 or not 0<=c<=100 or not -10<=y<=100:
            raise ValueError("Invalid bond terms")
        metrics = qd.fixed(c/100,y/100,int(t))
        line = [qd.fixed(c/100,(y+i/10)/100,int(t))["Price"] for i in range(-20,21)]
        axis = "Price · yield shift −200 to +200 bp"
    elif mode=="Options":
        s,k,t,r,v,call,p = map(number,values)
        if not (0<t<=50 and abs(r)<=50 and 0<v<=500 and call in (0,1)):
            raise ValueError("Invalid option terms")
        metrics = qd.european(s,k,t,r/100,v/100,bool(call),p)
        line = [max(0,(1 if call else -1)*(s*i/100-k))-p for i in range(50,151)]
        axis = "Expiry PnL · 50–150% of spot"
        source += " · Monte Carlo estimate"
    elif mode=="Risk":
        metrics,line = m.portfolio(vector(values[0]),vector(values[1]),*map(number,values[2:]))
        axis = "Portfolio returns (%) · input order"
    elif mode=="Execution":
        metrics,line = m.execution(vector(values[0]),vector(values[1]),number(values[2]))
        source = "Simulated · synthetic book"
        axis = "Input prices · equal intervals"
    elif mode=="Allocation":
        a,b,c,cap,shocks,confidence = values
        metrics,line = m.allocation(vector(a),vector(b),vector(c),number(cap),
                                    vector(shocks),number(confidence))
        axis = "Portfolio index · initial value 100"
        source = "Illustrative / user input · in-sample"
    elif mode=="POV":
        prices,volumes,size,rate,spread,impact,fee = values
        metrics,line = m.participation(vector(prices),vector(volumes),
                                       *map(number,[size,rate,spread,impact,fee]))
        axis = "Cumulative order filled (%) · interval"
        source = "Simulated buy · volume participation"
    elif mode=="Pairs":
        metrics,line = m.pairs(*map(vector,values))
        source = "Custom price series · hypothetical fills"
        axis = "Cumulative gross PnL · after warmup"
    else:
        raise ValueError("Unknown model")
    if not all(math.isfinite(x) for x in [*metrics.values(),*line]):
        raise ValueError("Nonfinite output")
    return dict(mode=mode,source=source,metrics=metrics,line=line,axis=axis,inputs=values)


@app.post("/calculate")
def run(data: Calculation):
    try:
        return calculate(data.model_dump())
    except (ValueError,KeyError,TypeError,IndexError,OverflowError) as err:
        raise HTTPException(422,str(err))
    except OSError:
        raise HTTPException(502,"Market data unavailable")


@app.post("/excel")
def excel(data: Calculation):
    out = run(data)
    wb = Workbook()
    ws = wb.active
    ws.append([out["mode"],out["source"]])
    for k,v in out["metrics"].items():
        ws.append([k,v])
    for i,v in enumerate(out["inputs"]):
        ws.append([f"Input {i+1}",str(v)])
        ws.cell(ws.max_row,2).data_type="s"
    ws.append(["Index",out["axis"]])
    for i,x in enumerate(out["line"]):
        ws.append([i,x])
    if "ledger" in out:
        tape = wb.create_sheet("Daily replay")
        tape.append(["Date UTC","BTC open","BTC close","ETH open","ETH close",
                     "Previous z","BTC side","Gross USD","Costs USD","Equity USD"])
        for row in out["ledger"]:
            tape.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(),media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


class Service(rpc.LabServicer):
    def Calculate(self,request,context):
        try:
            result = Struct()
            result.update(calculate(MessageToDict(request)))
            return result
        except Exception as err:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT,str(err))


def server(port=50051):
    srv = grpc.server(ThreadPoolExecutor(2))
    rpc.add_LabServicer_to_server(Service(),srv)
    bound = srv.add_insecure_port(f"127.0.0.1:{port}")
    srv.start()
    return srv,bound


if __name__=="__main__":
    import uvicorn
    handle,_ = server()
    try:
        uvicorn.run(app,host="127.0.0.1",port=8010)
    finally:
        handle.stop(1).wait()
