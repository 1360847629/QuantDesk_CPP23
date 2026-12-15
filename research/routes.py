"""Service routes for the private multi-asset workspace."""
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
        return HTMLResponse(html.replace('./analytics.html','/').replace('./index.html','/terminal/'))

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
