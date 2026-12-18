import tempfile,subprocess,os
from pathlib import Path

def check_itch(browser,base):
    with tempfile.TemporaryDirectory() as tmp:
        fixture=Path(tmp)/'fixture.gz'
        subprocess.run(['node','scripts/test_itch.js',fixture],check=True)
        page=browser.new_page(viewport={'width':375,'height':800})
        assert page.goto(base+'history-depth.html').ok
        page.locator('#file').set_input_files(str(fixture))
        page.locator('#load').click()
        page.locator('#panel').wait_for(state='visible')
        assert '0.9900' in page.locator('#book').inner_text()
        page.locator('#prev').click()
        assert '1.0000' in page.locator('#book').inner_text()
        page.close()
        print('Validated ITCH gzip replay and rewind')
        # Optional public archive smoke test. No exchange data enters dist.
        if os.getenv('GITHUB_EVENT_NAME')=='push':
            import gzip,urllib.request
            url='https://emi.nasdaq.com/ITCH/Nasdaq%20ITCH/01302019.NASDAQ_ITCH50.gz'
            prefix=Path(tmp)/'prefix'
            try:
                with urllib.request.urlopen(url,timeout=12) as src:
                    prefix.write_bytes(gzip.GzipFile(fileobj=src).read(8*1024*1024))
            except (OSError,EOFError) as exc:
                print('Archive unavailable:',exc)
                return
            subprocess.run(['node','scripts/test_itch.js',fixture,prefix],check=True)
