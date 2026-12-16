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
    assert not errors,errors
    browser.close()
