"""Test the built terminal, including deterministic exchange message handling."""
import sys
from playwright.sync_api import sync_playwright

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
    browser.close()
