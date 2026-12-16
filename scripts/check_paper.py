import sys
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pw:
    browser=pw.chromium.launch()
    p=browser.new_page()
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.add_init_script("""window.WebSocket=class {
        constructor(){window.feed=this;this.readyState=1}
        close(){this.readyState=3;this.onclose?.()}
    }""")
    p.goto(sys.argv[1]+'desk.html#Trading')
    def check(selector, word):
        expect(p.locator(selector)).to_contain_text(word)
    check('#risk','CVaR')
    p.fill('#qty','0.001')
    p.click('#send')
    check('#history','fill')
    p.select_option('#type','Limit')
    p.fill('#price','1')
    p.click('#send')
    p.click('[data-edit]')
    p.fill('#price','2')
    p.click('#send')
    check('#history','replaced')
    p.reload()
    p.click('[data-cancel]')
    check('#history','cancelled')
    p.click('#pause')
    expect(p.locator('#send')).to_be_disabled()
    p.set_viewport_size(dict(width=390,height=844))
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
    p.get_by_role('button',name='Experiments').click()
    check('#runs','Ridge forecast')
    p.get_by_role('button',name='Trading',exact=True).click()
    p.select_option('#mode','Live feed')
    p.evaluate("""feed.onmessage({data:JSON.stringify({type:'snapshot',product_id:'BTC-USD',
      bids:[[100,2]],asks:[[102,1]]})})""")
    check('#intraday','midpoint')
    check('#watch','102.00')
    p.click('#send')
    check('#notice','filled')
    p.evaluate('feed.close()')
    expect(p.locator('#send')).to_be_disabled()
    p.route('**/api/health',lambda route:route.fulfill(json={"status":"ok"},headers={"Access-Control-Allow-Origin":"*"}))
    p.get_by_role('button',name='Monitoring').click()
    p.get_by_role('button',name='Check health').click()
    check('#result','Healthy')
    check('#samples','100.0%')
    for width in (390,1440):
        p.set_viewport_size(dict(width=width,height=900))
        for name,label in [('Watchlist','SPY / QQQ'),('Portfolio','95% daily CVaR')]:
            p.get_by_role('button',name=name,exact=True).click()
            check('#view',label)
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
        p.select_option('#windowDays','63')
        check('#cursor','Drawdown')
        p.get_by_role('button',name='Watchlist',exact=True).click()
        p.get_by_role('button',name='AAPL',exact=True).click()
        check('#view','AAPL · Walk-forward')
    assert not errors,errors
    browser.close()
