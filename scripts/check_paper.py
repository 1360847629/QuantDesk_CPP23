import sys
from playwright.sync_api import sync_playwright, expect

with sync_playwright() as pw:
    browser=pw.chromium.launch()
    p=browser.new_page()
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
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
    assert not errors,errors
    browser.close()
