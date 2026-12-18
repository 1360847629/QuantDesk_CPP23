"""Exercise the public site without private credentials."""
from playwright.sync_api import sync_playwright
import sys
base=sys.argv[1]
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    from check_itch import check_itch
    check_itch(browser,base)
    perf=browser.new_page()
    assert perf.goto(base+"performance.html").ok
    for width in (1280,375,320):
        perf.set_viewport_size({"width":width,"height":900})
        for label,delta in (("P50","6.4%"),("P99","86.2%")):
            perf.get_by_role("button",name=label,exact=True).click()
            assert perf.locator("#delta").inner_text()==delta
            assert perf.evaluate("document.documentElement.scrollWidth<=innerWidth")
    perf.locator("summary").click()
    assert perf.locator("details p").first.is_visible()
    assert "678.067" in perf.request.get(base+"replay-results.csv").text()
    assert perf.goto(base+"replay.html").ok
    perf.locator("#results table").first.wait_for()
    perf.locator("select[name=symbol]").select_option("QQQ")
    perf.locator("select[name=side]").select_option("-1")
    perf.get_by_role("button",name="Run simulation").click()
    perf.locator("#results table").first.wait_for()
    assert "QQQ" in perf.locator("#msg").inner_text()
    assert "Sell" in perf.locator("#msg").inner_text()
    assert perf.evaluate("document.documentElement.scrollWidth<=innerWidth")
    perf.close()
    print("VALIDATED execution lab")
    print("VALIDATED replay dashboard and CSV")
    page=browser.new_page()
    page.on("pageerror",lambda err:print(err))
    page.goto(base,wait_until="domcontentloaded")
    page.get_by_text("Analysis complete",exact=False).first.wait_for(timeout=20000)
    assert page.get_by_role("link",name="Markets & risk",exact=True).is_visible()
    page.get_by_role("link",name="Markets & risk",exact=True).click()
    page.get_by_role("button",name="Matching",exact=True).click()
    page.locator("summary").click()
    send=page.get_by_role("button",name="Run locally")
    send.click()
    page.get_by_text("resting 10",exact=False).wait_for()
    page.get_by_label("Side").select_option(label="Buy")
    send.click()
    page.get_by_text("Maker #1",exact=False).wait_for()
    print("VALIDATED interactive FIFO in WebAssembly")
    page.go_back()
    page.locator("#run").wait_for()
    page.get_by_role("link",name="Market analytics").click()
    page.locator("strong").first.wait_for()
    assert "Coinbase" in page.locator("#status").inner_text()
    page.locator("summary").click()
    assert page.locator("tbody tr").count()==90
    for desk in ["BTC","Treasury","Options","Allocation","POV","Risk","Execution","Custom pairs","Curve","Bonds","Pairs"]:
        page.get_by_role("button",name=desk,exact=True).click()
        assert page.locator("article strong").count()>0
        assert page.locator("polyline").get_attribute("points")
        if desk=="BTC":
            assert "Recorded" in page.locator("#status").inner_text()
    def calculate():
        page.get_by_role('button',name='Calculate',exact=True).click()
        page.wait_for_function("!document.querySelector('#status').textContent.startsWith('Calculating')",timeout=60000)
        status=page.locator('#status').inner_text()
        assert status.startswith('Recalculated'),status
    for desk in ['Bonds','Options','Curve','Risk','Allocation','Custom pairs','POV','Execution','Treasury','Pairs']:
        page.get_by_role('button',name=desk,exact=True).click()
        def metrics():
            return page.locator('article div').evaluate_all('els=>Object.fromEntries(els.map(v=>[v.firstChild.textContent,Number(v.lastChild.textContent)]))')
        before=metrics()
        calculate()
        after=metrics()
        assert before and before.keys()==after.keys()
        for k in before:
            tolerance=.4 if k=='Monte Carlo' else .0001
            assert abs(before[k]-after[k])<tolerance,(desk,k,before[k],after[k])
    from openpyxl import load_workbook
    def export():
        with page.expect_download(timeout=45000) as download:
            page.locator('#excel').click()
        with open(download.value.path(),'rb') as fh:
            return load_workbook(fh,data_only=True)
    page.locator('form input').first.fill('30')
    calculate()
    assert page.locator('tbody tr').count()==30
    assert export()['Daily replay'].max_row==31
    page.get_by_role('button',name='Bonds',exact=True).click()
    page.locator('form input').first.fill('0')
    assert page.locator('#excel').is_disabled()
    calculate()
    expected=100/1.025**20
    assert abs(metrics()['Price']-expected)<.0001
    wb=export()
    assert abs(dict(wb['Summary'].values)['Price']-expected)<.0001
    assert wb['Inputs']['B2'].value==0
    page.locator('form input').first.fill('-1')
    page.locator('.primary').click()
    page.get_by_text('Invalid bond terms',exact=False).wait_for()
    assert page.locator('#excel').is_disabled()
    print('VALIDATED editable browser analytics, cross-engine parity, Excel and input rejection')
    page.get_by_role('button',name='Pairs',exact=True).click()
    page.set_viewport_size({"width":390,"height":844})
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.locator("header").get_by_role("link",name="Backtest terminal",exact=True).click()
    page.locator("#run").wait_for()
    print("Verified public backtest, analytics, 90 daily entries and mobile layout")
    page.goto(base)
    page.get_by_role("link",name="Documentation",exact=True).click()
    for destination in ["guide","windows","terminal","cloud"]:
        assert page.goto(base+destination+".html").ok
        assert page.locator("main h1").count()
        assert not page.locator('a[href$=".md"]').count()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert "post" in page.request.get(base+"api/openapi.json").json()["paths"]["/calculate"]
    print("Verified public documentation and OpenAPI schema")
    page.goto(base+'analytics.html')
    cloud=page.locator('#cloud')
    assert cloud.is_hidden()
    page.get_by_role('button',name='Bonds',exact=True).click()
    endpoint='https://quantdeskcpp23-production.up.railway.app/calculate'
    page.route(endpoint,lambda route: route.abort())
    page.locator('form input').first.fill('0')
    cloud.click()
    page.wait_for_function("document.querySelector('#status').textContent.startsWith('Recalculated')",timeout=60000)
    assert 'Cloud request failed' in page.locator('#engine').inner_text()
    assert abs(metrics()['Price']-expected)<.0001
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    print('Verified automatic browser fallback on network failure')
    status=browser.new_page()
    assert status.goto(base+"desk.html").ok
    status.get_by_role("link",name="System status",exact=True).click()
    status.wait_for_url("**/status.html")
    api="https://quantdeskcpp23-production.up.railway.app"
    status.route(api+"/api/health",lambda route:route.fulfill(json={"status":"ok"},headers={"Access-Control-Allow-Origin":"*"}))
    status.route(api+"/api/crypto/status",lambda route:route.fulfill(json={"connected":True,"uptime_seconds":120,"failures":0,"events":42,"products":{"BTC-USD":{"status":"fresh","last_price_usd":100,"received_seconds_ago":1},"ETH-USD":{"status":"fresh","last_price_usd":10,"received_seconds_ago":2}}},headers={"Access-Control-Allow-Origin":"*"}))
    status.reload()
    status.wait_for_function("document.querySelector('#health').textContent==='Healthy' && document.querySelector('#connection').textContent==='Connected' && !document.querySelector('#refresh').disabled")
    assert status.locator("#latency").inner_text().endswith(" ms")
    assert "1 / 1" in status.locator("#availability").inner_text()
    assert "fresh" in status.locator("#btc").inner_text()
    assert "fresh" in status.locator("#eth").inner_text()
    for width in (1280,375,320):
        status.set_viewport_size({"width":width,"height":900})
        assert status.evaluate("document.documentElement.scrollWidth<=innerWidth")
    status.unroute(api+"/api/health")
    status.unroute(api+"/api/crypto/status")
    status.route(api+"/api/**",lambda route:route.abort())
    status.locator("#refresh").click()
    status.wait_for_function("!document.querySelector('#refresh').disabled")
    assert status.locator("#health").inner_text()=="Check failed"
    assert status.locator("#btc").inner_text()=="Unavailable"
    assert "1 / 2" in status.locator("#availability").inner_text()
    status.close()
    print("VALIDATED status navigation, packaging, simulated healthy and failed responses, mobile layout")
    browser.close()
