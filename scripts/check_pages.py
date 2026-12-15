"""Exercise the public site without private credentials."""
from playwright.sync_api import sync_playwright
import sys
base=sys.argv[1]
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    page=browser.new_page()
    page.on("pageerror",lambda err:print(err))
    page.goto(base,wait_until="domcontentloaded")
    page.get_by_text("Analysis complete",exact=False).first.wait_for(timeout=20000)
    assert page.get_by_role("link",name="Markets & risk",exact=True).is_visible()
    page.get_by_role("link",name="Markets & risk",exact=True).click()
    page.get_by_role("button",name="Matching",exact=True).click()
    page.locator("summary").click()
    send=page.get_by_role("button",name="Run locally")
    send.click()
    page.get_by_text("resting 10",exact=False).wait_for()
    page.get_by_label("Side").select_option(label="Buy")
    send.click()
    page.get_by_text("Maker #1",exact=False).wait_for()
    print("VALIDATED interactive FIFO in WebAssembly")
    page.go_back()
    page.locator("#run").wait_for()
    page.get_by_role("link",name="Market analytics").click()
    page.locator("strong").first.wait_for()
    assert "Coinbase" in page.locator("#status").inner_text()
    page.locator("summary").click()
    assert page.locator("tbody tr").count()==90
    for desk in ["BTC","Treasury","Options","Allocation","POV","Risk","Execution","Custom pairs","Curve","Bonds","Pairs"]:
        page.get_by_role("button",name=desk,exact=True).click()
        assert page.locator("article strong").count()>0
        assert page.locator("polyline").get_attribute("points")
        if desk=="BTC":
            assert "Recorded" in page.locator("#status").inner_text()
    page.set_viewport_size({"width":390,"height":844})
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.locator("header").get_by_role("link",name="Backtest terminal",exact=True).click()
    page.locator("#run").wait_for()
    print("Verified public backtest, analytics, 90 daily entries and mobile layout")
    browser.close()
