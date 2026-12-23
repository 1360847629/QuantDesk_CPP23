from test_dashboard import account,positions,orders,patch,d
from playwright.sync_api import sync_playwright
import threading
with d.HTTPServer(('127.0.0.1',8765),d.Handler) as server, sync_playwright() as pw:
    import hashlib, secrets
    password = secrets.token_urlsafe(24)
    server.owner_digest = hashlib.sha256(password.encode()).digest()
    threading.Thread(target=server.serve_forever,daemon=True).start()
    b=pw.chromium.launch()
    p=b.new_page()
    url='http://127.0.0.1:8765/'
    with patch.object(d,'snapshot',return_value=(account,positions,orders)):
        assert p.goto(url).status == 401
        p.fill('input[name=password]',password)
        p.get_by_text('Sign in',exact=True).click()
        p.locator('tbody').first.wait_for()
        for width in [390,1280]:
            p.set_viewport_size({'width':width,'height':850})
            r=p.goto(url)
            assert r.status==200 and 'no-store' in r.headers['cache-control']
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert p.locator('tbody').count()==2
        assert p.request.post(url).status==405
        import controls
        from datetime import datetime,timezone
        def read(path,**kwargs):
            assert kwargs.get("method","GET")=="GET"
            if path.startswith("/v2/stocks/quotes"):
                return dict(quotes={"SPY":dict(t=datetime.now(timezone.utc).isoformat(),bp=90,ap=91)})
            if path.startswith("/v2/stocks/bars"):
                return dict(bars={k:[dict(t=f"2025-01-{i:02d}",c=100+i) for i in range(1,24)] for k in controls.SYMBOLS})
            if path.startswith("/v2/account/portfolio"):return dict(equity=[100,110,99])
            if path=="/v2/account":return dict(account,status="ACTIVE")
            return []
        with patch.object(controls,"request",side_effect=read):
            for route,word in [("quotes","Recent"),("research","Log spread"),("preview","Check risk")]:
                p.goto(url+route)
                assert word in p.locator("body").inner_text()
            p.get_by_text("Check risk").click()
            p.get_by_text("Preview passed",exact=False).wait_for(timeout=4000)
    with patch.object(d,'snapshot',side_effect=ValueError):
        assert p.goto(url).status==503 and '100,010' not in p.content()
    b.close()
    server.shutdown()
