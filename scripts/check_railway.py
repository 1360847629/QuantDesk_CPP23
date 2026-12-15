"""Run the PR dashboard in Chromium under the Pages origin against real Railway."""
from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser=pw.chromium.launch()
    page=browser.new_page()
    page.on("pageerror",lambda e: print(e))
    url='https://1360847629.github.io/QuantDesk_CPP23/analytics.html'
    page.route(url,lambda route: route.fulfill(path=Path("dist/analytics.html"),content_type="text/html"))
    page.goto(url)
    for name in ['Bonds','Options','Curve','Risk','Execution','POV']:
        page.get_by_role('button',name=name,exact=True).click()
        def numbers():
            return page.locator('article div').evaluate_all('els=>Object.fromEntries(els.map(v=>[v.firstChild.textContent,Number(v.lastChild.textContent)]))')
        snapshot=numbers()
        page.locator('#cloud').click()
        page.wait_for_function("!document.querySelector('#engine').textContent.startsWith('Connecting')",timeout=25000)
        status=page.locator('#engine').inner_text()
        print(name,status,flush=True)
        assert 'round trip' in status,status
        result=numbers()
        assert result.keys()==snapshot.keys()
        for key in result:
            assert abs(result[key]-snapshot[key])<(.4 if key=='Monte Carlo' else .0001),key
    browser.close()
