from test_dashboard import account,positions,orders,patch,d
from playwright.sync_api import sync_playwright
import threading
with d.HTTPServer(('127.0.0.1',8765),d.Handler) as server, sync_playwright() as pw:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    b=pw.chromium.launch()
    p=b.new_page()
    url='http://127.0.0.1:8765/'
    with patch.object(d,'snapshot',return_value=(account,positions,orders)):
        for width in [390,1280]:
            p.set_viewport_size({'width':width,'height':850})
            r=p.goto(url)
            assert r.status==200 and 'no-store' in r.headers['cache-control']
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert p.locator('tbody').count()==2
        assert p.request.post(url).status==501
    with patch.object(d,'snapshot',side_effect=ValueError):
        assert p.goto(url).status==503 and '100,010' not in p.content()
    b.close()
    server.shutdown()
