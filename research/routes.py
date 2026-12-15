"""Service routes for the private multi-asset workspace."""
import asyncio
from fastapi import WebSocket, WebSocketDisconnect
import threading
from pathlib import Path
from time import monotonic

from fastapi import HTTPException
from fastapi.responses import FileResponse, HTMLResponse
import markets

ROOT=Path(__file__).resolve().parent
jobs={'history':(markets.archive,3600),'engine':(markets.demo,300),'exchange':(markets.capture,60)}
locks={k:threading.Lock() for k in jobs}
cache={}


def register(app):
    @app.get('/markets.html')
    def dashboard():
        html=(ROOT/'markets.html').read_text()
        return HTMLResponse(html.replace("<body>", "<body data-native>" if (ROOT/"stream").is_file() else "<body>").replace('./analytics.html','/').replace('./index.html','/terminal/'))

    @app.get('/markets.js')
    def script():
        return FileResponse(ROOT/'markets.js')

    @app.get('/depth.js')
    def depth():
        return FileResponse(ROOT/'depth.js')

    @app.get('/feeds/{name}.json')
    def feeds(name:str):
        if name not in jobs:
            raise HTTPException(404)
        work,ttl=jobs[name]
        with locks[name]:
            if name not in cache or monotonic()-cache[name][0]>=ttl:
                result=work()
                cache[name]=(monotonic(),result)
            return cache[name][1]

    @app.websocket('/native/{asset}')
    async def stream(ws: WebSocket,asset:str):
        # Each browser session starts a fresh book. Never accept arbitrary URLs.
        if asset not in ('BTC','ETH') or not (ROOT/'stream').is_file():
            await ws.close(code=1008)
            return
        await ws.accept()
        proc=await asyncio.create_subprocess_exec(str(ROOT/'stream'),asset,
                                                   stdout=asyncio.subprocess.PIPE)
        disconnect=asyncio.create_task(ws.receive())
        try:
            while not disconnect.done():
                line=await asyncio.wait_for(proc.stdout.readline(),timeout=18)
                if not line or disconnect.done():
                    break
                await asyncio.wait_for(ws.send_text(line.decode()),timeout=5)
        except (asyncio.TimeoutError,WebSocketDisconnect,OSError):
            pass
        finally:
            disconnect.cancel()
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            await proc.wait()
            if ws.client_state.name=='CONNECTED':
                await ws.close()
