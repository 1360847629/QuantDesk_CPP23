from playwright.sync_api import sync_playwright
import sys

with sync_playwright() as pw:
    browser=pw.chromium.launch()
    page=browser.new_page()
    page.set_default_timeout(45000)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(sys.argv[1]+'markets.html')
    page.wait_for_selector('canvas')
    def click(name):
        page.get_by_role('button',name=name,exact=True).click()
    for sym in ['MSFT','QQQ','SPY','TLT','AAPL']:
        page.locator('select').select_option(label=sym)
        assert page.locator('tbody tr').count()>20
    click('Portfolio')
    page.wait_for_selector('table')
    assert page.locator('table').count()==2
    click('Factors')
    page.wait_for_selector('tbody tr')
    assert page.locator('tbody tr').count()==6
    page.locator('select').select_option(label='AAPL')
    click('US options')
    page.wait_for_selector('tbody tr')
    assert page.locator('select').count()==2
    assert page.locator('select').first.locator('option').count()>=2
    click('Macro')
    page.wait_for_selector('canvas')
    for s in ['GDP','CPIAUCSL','UNRATE','FEDFUNDS']:
        page.locator('select').select_option(label=s)
    for name in ['Depth','Trades','Chain','Matching']:
        click(name)
        page.wait_for_selector('tbody tr')
        if name in ['Depth','Trades']:
            page.locator('select').select_option(label='ETH')
            page.wait_for_selector('tbody tr')
    page.set_viewport_size(dict(width=390,height=844))
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert not errors,errors
    print('VALIDATED nine market views, equity selectors, depth and mobile layout')
    browser.close()
