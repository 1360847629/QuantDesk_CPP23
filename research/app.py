from pricing_core import Calculation, calculate, server, Service, rpc
import io
import json
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from openpyxl import Workbook
import routes
import qd

from fastapi import Request as HttpRequest
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
import backtest_service as engine

app = FastAPI(title="QuantDesk Research", version="2.0")
routes.register(app)
app.mount("/terminal", StaticFiles(directory=engine.ROOT / "web", html=True), name="terminal")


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


if __name__=="__main__":
    import uvicorn
    handle,_ = server()
    try:
        uvicorn.run(app,host="127.0.0.1",port=8010)
    finally:
        handle.stop(1).wait()
