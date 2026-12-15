import io
import math
import subprocess
import sys
import time
import urllib.request
import grpc
from google.protobuf.struct_pb2 import Struct
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from playwright.sync_api import sync_playwright
import app
import models as m
import qd

bond = qd.fixed(.05,.05,10)
assert abs(bond["Price"]-100)<1e-9
assert abs(bond["Modified duration"]-7.79458)<.0001
assert 73<bond["Convexity"]<74
call = qd.european(100,100,1,.05,.2,True,10.45058357)
put = qd.european(100,100,1,.05,.2,False,5.573526)
assert abs(call["Black-Scholes"]-10.45058357)<1e-7
assert abs(call["Black-Scholes"]-put["Black-Scholes"]-100*(1-math.exp(-.05)))<1e-9
assert abs(call["IV %"]-20)<1e-5
assert abs(call["Delta"]-.63683065)<1e-6
assert abs(call["Monte Carlo"]-call["Black-Scholes"])<.35
assert all(abs(x-200*math.log(1.02))<1e-8 for x in m.curve([4]*8)[1])
assert qd.risk([1,2,3,4],.625)==(3,11/3)
assert m.portfolio([1,-1,0],[-1,1,0],95,-10,-4)[0]["Stress PnL %"]==-7
book=m.Book()
book.limit(False,102,2)
book.limit(False,101,1)
assert book.limit(True,102,2)==[(101,1),(102,1)]
assert book.ask=={102:1}
assert m.execution([10,20],[1,3],100.)[0]["VWAP"]==17.5
from unittest.mock import patch
with patch("app.urlopen",return_value=io.BytesIO(b'{"bid":"99","ask":"101","price":"100","time":"2020-01-01T00:00:00Z"}')):
    btc=app.calculate({"mode":"BTC"})
    assert btc["metrics"]["Spread bp"]==200 and "stale" in btc["source"]
csv_data=b"Date,1 Yr,2 Yr,3 Yr,5 Yr,7 Yr,10 Yr,20 Yr,30 Yr\\n01/03/2024,4,4,4,4,4,4,4,4\\n"
with patch("models.urlopen",return_value=io.BytesIO(csv_data.replace(b"\\n",b"\n"))):
    assert "01/03/2024" in app.calculate({"mode":"Treasury","values":["2024"]})["source"]
client=TestClient(app.app)
payload={"mode":"Bonds","values":["5","5","10"]}
assert client.get("/api/health").status_code==200
assert client.post("/api/backtest",json={"asset":"unknown"}).status_code==400
assert client.post("/api/backtest",json={"asset":"crypto"}).json()["rows"]>0
assert qd.fixed(coupon=.05,yield_rate=.05,years=10)==bond
assert client.post("/calculate",json={"mode":"Risk"}).status_code==422
assert client.post("/calculate",json=payload).status_code==200
assert load_workbook(io.BytesIO(client.post("/excel",json=payload).content)).active["A1"].value=="Bonds"
srv,port=app.server(0)
try:
    msg=Struct()
    msg.update(payload)
    with grpc.insecure_channel(f"127.0.0.1:{port}") as channel:
        assert abs(app.rpc.LabStub(channel).Calculate(msg,timeout=5)["metrics"]["Price"]-100)<1e-8
finally:
    srv.stop(0)
print("Numerical, REST, Excel and gRPC checks passed")
proc=subprocess.Popen([sys.executable,"-m","uvicorn","app:app","--port","8011"])
try:
    url="http://127.0.0.1:8011/"
    for i in range(100):
        try:
            urllib.request.urlopen(url,timeout=1).close()
            break
        except OSError:
            time.sleep(.1)
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        page=browser.new_page()
        with page.expect_response("**/api/backtest") as demo:
            page.goto(url+"terminal/")
        assert demo.value.ok and demo.value.json()["rows"]>0
        page.wait_for_function("document.getElementById('status').textContent.includes('Analysis complete')")
        page.get_by_role("link",name="Analytics lab").click()
        page.wait_for_selector("strong")
        for mode in ["Options","Curve","Pairs","Risk","Execution","Bonds"]:
            page.get_by_role("button",name=mode,exact=True).click()
            page.wait_for_selector("strong")
            assert page.locator("polyline").get_attribute("points")
        page.locator("input").first.fill("0")
        page.get_by_text("Calculate",exact=True).click()
        page.wait_for_selector("strong")
        assert "100.00000" not in page.locator("strong").all_text_contents()
        page.set_viewport_size({"width":390,"height":844})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.get_by_role("link",name="Backtest terminal").click()
        page.wait_for_selector("#run")
        browser.close()
        print("Chromium dashboard checks passed")
finally:
    proc.terminate()
    proc.wait()
