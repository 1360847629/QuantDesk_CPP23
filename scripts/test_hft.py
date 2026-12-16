"""python scripts/test_hft.py http://localhost:8044/"""
import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page()
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.add_init_script("""window.WebSocket=class {
        constructor(){window.mock=this}
        emit(m){this.onmessage({data:JSON.stringify({product_id:'BTC-USD',...m})})}
        close(){}
    }""")
    page.goto(sys.argv[1]+'hft.html')
    assert page.evaluate("!!window.mock && events.length===0 && !depth")
    page.evaluate("mock.onclose()")
    assert 'unavailable' in page.inner_text('#state')
    assert page.evaluate("!depth && !events.length")
    page.click('#demo')
    assert 'Synthetic' in page.inner_text('#state')
    page.click('#stop')
    for width in [375,1280]:
        page.set_viewport_size(dict(width=width,height=800))
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.evaluate("""()=>{
      delay.value=0;live.click();
      mock.emit({type:'snapshot',bids:[[100,2],[99,3]],asks:[[102,4]]});
      mock.emit({type:'l2update',changes:[['buy','100','0']]});
      for(let i=0;i<8;i++){
        const m={type:'match',side:'buy',price:'99',size:'.001',trade_id:i};
        mock.emit(m);mock.emit(m);
        mock.emit({type:'l2update',changes:[['buy','99','2']]});
      }
      mock.onclose()
    }""")
    page.wait_for_timeout(250)
    assert 'paused' in page.inner_text('#state')
    assert page.evaluate('events.length===18 && sim.pos===.005 && sim.cost>0 && mids.at(-1)===100.5')
    before=page.inner_text('#results')
    page.click('#replay')
    page.wait_for_timeout(250)
    assert before==page.inner_text('#results')
    page.route("https://s3.tradingview.com/**",lambda route:route.fulfill(content_type="application/javascript",body=""))
    for symbol in ['AAPL','MSFT','NVDA','TSLA','AMZN','META','GOOGL','SPY','QQQ','IWM','DIA']:
        page.select_option('#instrument',symbol)
        assert page.locator('#equity').is_visible() and not page.locator('#cryptoPanel').is_visible()
        assert page.inner_text('#lookup')==symbol
        assert page.locator('#cboe').is_visible()
        assert page.locator('#cboe').get_attribute('href')=='https://www.cboe.com/markets/us/equities/market-statistics/book-viewer'
        assert symbol in page.locator('#widget iframe').get_attribute('srcdoc')
        assert page.evaluate('!socket && !events.length')
    for symbol in ['ETH','LTC','SOL','BTC']:
        page.select_option('#instrument',symbol+'-USD')
        assert page.evaluate('product')==symbol+'-USD'
        assert page.locator('#cryptoPanel').is_visible()
        assert not page.locator('#cboe').is_visible()
        assert symbol in page.locator('.base').first.inner_text()
    assert not errors,errors
    real=browser.new_page()
    real.goto(sys.argv[1]+'hft.html')
    from playwright.sync_api import TimeoutError
    try:
        real.wait_for_function("events.some(e=>e[1]==='T') && events.filter(e=>e[1]==='D').length>1",timeout=15000)
    except TimeoutError:
        print("HFT live probe incomplete",real.inner_text('#state'),real.inner_text('#info'))
    else:
        print("Verified HFT live Coinbase BTC-USD depth, updates and trades",real.inner_text('#info'))
    for pair in ['ETH-USD','SOL-USD','LTC-USD']:
        real.select_option('#instrument',pair)
        try:
            real.wait_for_function("depth && events.length>1",timeout=10000)
            print('Verified Coinbase depth',pair)
        except TimeoutError:
            print('Unconfirmed Coinbase depth',pair)
    real.select_option('#instrument','AAPL')
    try:
        real.frame_locator('#widget iframe').locator('iframe').first.wait_for(timeout=12000)
        print('AAPL TradingView widget loaded')
    except TimeoutError:
        print('AAPL external widget not confirmed')
    browser.close()
