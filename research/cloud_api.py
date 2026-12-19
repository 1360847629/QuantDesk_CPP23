"""Public, bounded analytics gateway. gRPC stays on loopback."""
import math
import asyncio
import os
import crypto_monitor
from contextlib import asynccontextmanager
import grpc
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from google.protobuf.json_format import MessageToDict
from google.protobuf.struct_pb2 import Struct
import pricing_core as lab

@asynccontextmanager
async def lifespan(api):
    server, port = lab.server(0)
    try:
        async with grpc.aio.insecure_channel(f"127.0.0.1:{port}") as channel:
            api.state.rpc = lab.rpc.LabStub(channel)
            monitor = crypto_monitor.Monitor() if os.getenv("QD_CRYPTO_MONITOR", "1") == "1" else None
            api.state.monitor = monitor
            task = asyncio.create_task(monitor.run()) if monitor else None
            try:
                yield
            finally:
                if task:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
    finally:
        server.stop(1).wait()

api = FastAPI(title="QuantDesk pricing and risk", lifespan=lifespan)
api.add_middleware(CORSMiddleware, allow_origins=["https://1360847629.github.io"],
                   allow_methods=["POST","GET"], allow_headers=["Content-Type"])

@api.middleware("http")
async def bounded(request: Request, call_next):
    if request.method == "POST":
        length = request.headers.get("content-length","")
        if not length.isdecimal() or len(length)>5 or int(length)>16384:
            return JSONResponse({"detail":"Send a JSON body up to 16 KiB with Content-Length"},413)
    return await call_next(request)

async def invoke(payload):
    msg = Struct()
    msg.update(payload)
    try:
        return MessageToDict(await api.state.rpc.Calculate(msg, timeout=5))
    except grpc.aio.AioRpcError as exc:
        if exc.code()==grpc.StatusCode.INVALID_ARGUMENT:
            raise HTTPException(422,"Check the model inputs") from exc
        raise HTTPException(503,"Analytics unavailable") from exc

@api.get("/api/health")
async def health():
    result = await invoke({"mode":"Bonds","values":[0,5,10]})
    if not math.isclose(result["metrics"]["Price"],100/1.025**20,rel_tol=1e-7):
        raise HTTPException(503,"Pricing check failed")
    return {"status":"ok","engine":"C++23","transport":"gRPC"}

from typing import Literal

class Model(lab.Calculation):
    mode: Literal["Bonds","Options","Risk","Curve","Execution","POV"]

@api.post("/calculate")
async def calculate(data: Model):
    """Example bond input in percent and years — {"mode":"Bonds","values":[4,5,10]}."""
    if any(isinstance(v,str) and (len(v)>2048 or v.count(",")>255) for v in data.values):
        raise HTTPException(422,"Vector limit exceeded")
    return await invoke(data.model_dump())

@api.get("/api/crypto/status")
async def crypto_status():
    """Last observed trade prices, not executable bids or asks."""
    monitor = api.state.monitor
    return JSONResponse(monitor.status() if monitor else {"status": "disabled"},
                        headers={"Cache-Control": "no-store"})
