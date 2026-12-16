"""Test the built terminal, including deterministic exchange message handling."""
import sys
from playwright.sync_api import sync_playwright, TimeoutError

with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page()
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('console',lambda m:print(m.text[:160]) if m.type=='error' else None)
    page.add_init_script("""window.WebSocket=class {
        constructor(){window.mock=this}
        close(){}
        emit(obj){this.onmessage({data:JSON.stringify({...obj,product_id:'BTC-USD'})})}
    }""")
    page.goto(sys.argv[1]+'desk.html')
    page.locator('#book table').wait_for(timeout=12000)
    assert 'snapshot' in page.locator('#feed').inner_text()
    page.evaluate("mock.emit({type:'snapshot',bids:[[100,3]],asks:[[102,4]]})")
    assert 'live' in page.locator('#feed').inner_text()
    assert '101.00' in page.locator('#tick').inner_text()
    page.evaluate("mock.onclose()")
    assert 'snapshot' in page.locator('#feed').inner_text()
    page.locator('#asset').select_option('AAPL')
    page.locator('#range').select_option('21')
    assert 'AAPL' in page.locator('section h2').first.inner_text()
    page.locator('canvas').press('ArrowLeft')
    assert 'Vol' in page.locator('#cursor').inner_text()
    views={'Overview':'#book table','Strategies':'#csv','Factors':'#portfolio',
           'Volatility':'#metric','Treasuries':'#diff table','Performance':'#bench',
           'Architecture':'#component'}
    for width in (1440,390):
        page.set_viewport_size(dict(width=width,height=900))
        for tab,selector in views.items():
            page.get_by_role('button',name=tab,exact=True).click()
            page.locator(selector).wait_for(timeout=5000)
            if tab=='Strategies':
                assert page.locator('tbody tr').count()==4
                with page.expect_download() as dl:
                    page.locator('#csv').click()
                assert len(dl.value.path().read_text().splitlines())>1000
            if tab=='Factors':
                page.locator(selector).select_option('SPY')
                assert '100.00%' in page.locator('#parts').inner_text()
            if tab=='Volatility':
                page.locator(selector).select_option('Gamma')
                page.locator('#heat button').last.click()
                assert 'Strike' in page.locator('#contract').inner_text()
            if tab=='Treasuries':
                assert 'Change bp' in page.locator('#diff').inner_text()
            if tab=='Performance':
                page.locator('#task').select_option('Bar replay')
                assert 'P99.9' in page.locator('#bench').inner_text()
            if tab=='Architecture':
                page.get_by_role('button',name='gRPC',exact=True).click()
                assert 'loopback' in page.locator(selector).inner_text()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),(tab,width)
    assert not errors,errors
    print('Verified workstation views, mobile, CSV, simulated ticker and disconnect fallback')
    # Exercise the public read-only monitor without contacting the production API.
    import time
    stream=browser.new_page()
    stream.on('pageerror',lambda e:errors.append(str(e)))
    mode='fresh'
    def ticker(route):
        if mode=='offline':
            return route.abort()
        now=time.time()
        products={k:dict(status='fresh',last_price_usd=v,received_seconds_ago=1,
            exchange_time_unix=now-(90 if mode=='stale' and k=='ETH-USD' else 1))
            for k,v in [('BTC-USD',50000),('ETH-USD',2000)]}
        route.fulfill(json=dict(connected=mode!='retry',events=142,failures=0,
            uptime_seconds=7500,products=products),headers={'Access-Control-Allow-Origin':'*'})
    stream.route('**/api/crypto/status',ticker)
    stream.goto(sys.argv[1]+'desk.html#Live')
    stream.get_by_text('$7,000.00',exact=True).wait_for(timeout=6000)
    assert '−$700.00' in stream.locator('#marks').inner_text()
    stream.locator('#holdings input').first.fill('0.2')
    assert '$12,000.00' in stream.locator('#marks').inner_text()
    for width in (1440,390):
        stream.set_viewport_size(dict(width=width,height=900))
        assert stream.evaluate('document.documentElement.scrollWidth<=innerWidth')
    for mode in ('stale','retry','offline','fresh'):
        stream.reload()
        if mode=='offline':
            stream.get_by_text('API unreachable',exact=False).wait_for(timeout=6000)
        else:
            stream.locator('#telemetry strong').first.wait_for(timeout=6000)
        if mode=='retry':
            assert 'reconnecting' in stream.locator('#connection').inner_text()
        if mode!='fresh':
            assert 'paused' in stream.locator('#marks').inner_text()
    assert stream.locator('#recent tbody tr').count() in (1,2)
    with stream.expect_download() as history:
        stream.locator('#sampleExport').click()
    assert '50000,2000' in history.value.path().read_text()
    stream.get_by_role('button',name='Overview',exact=True).click()
    stream.locator('#book table').wait_for()
    stream.close()
    assert not errors,errors
    print('Verified Railway monitor, shocks, offline states and persisted CSV')
    # Test real CORS from the Pages origin using this branch's workstation.
    from pathlib import Path
    root=Path.cwd()
    deployed=browser.new_page()
    origin='https://1360847629.github.io/QuantDesk_CPP23/'
    def preview(route):
        file=root/'dist'/route.request.url[len(origin):].split('?')[0].split('#')[0]
        if file.resolve().is_relative_to((root/'dist').resolve()) and file.is_file():
            route.fulfill(path=file)
        else:
            route.abort()
    deployed.route(origin+'**',preview)
    deployed.goto(origin+'desk.html#Live')
    deployed.locator('#connection').wait_for()
    deployed.wait_for_function("document.querySelector('#connection').textContent !== 'Connecting…'",timeout=16000)
    print('Railway integration:',deployed.locator('#connection').inner_text(),
          deployed.locator('#liveQuotes').inner_text()[:200])
    deployed.close()
    # The live check is separate from deterministic mock coverage.
    live=browser.new_page(viewport={"width":1440,"height":1050})
    live.goto(sys.argv[1]+'desk.html')
    live.locator('#book table').wait_for()
    try:
        live.wait_for_function("""() => document.querySelector('#feed').textContent.includes('live')
            && document.querySelector('#feed').dataset.updates>0""",timeout=14500)
    except TimeoutError:
        assert 'snapshot' in live.locator('#feed').inner_text()
        print('Coinbase stream unavailable on runner. Dated fallback verified.')
    else:
        assert live.locator('#book tbody tr').count()==9
        print('Verified live Coinbase snapshot + incremental depth',live.locator('#feed').inner_text())
    live.screenshot(path='workstation.png',full_page=True)
    browser.close()

import subprocess
subprocess.run([sys.executable, "scripts/test_hft.py", sys.argv[1]], check=True)
