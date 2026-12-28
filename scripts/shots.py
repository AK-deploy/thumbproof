import functools, glob, http.server, os, sys, tempfile, threading
from playwright.sync_api import sync_playwright
out=(sys.argv[1] if len(sys.argv)>1 else tempfile.gettempdir())+'/'
shell=sorted(glob.glob(os.path.expanduser('~/Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell')))[-1]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
s=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Q,directory='web')); threading.Thread(target=s.serve_forever,daemon=True).start()
u=f'http://127.0.0.1:{s.server_port}/'
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=shell); errs=[]
    pg=b.new_page(viewport={'width':1440,'height':810}); pg.on('console',lambda m:errs.append(m.text) if m.type=='error' else None); pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.goto(u); pg.wait_for_timeout(2900); pg.screenshot(path=out+'web_cover.png')
    pg.click('#check'); pg.wait_for_selector('#note:not(:empty)'); pg.wait_for_timeout(300); pg.screenshot(path=out+'web_note.png'); pg.wait_for_function("document.getElementById('field').textContent==='signed'",timeout=16000); pg.wait_for_timeout(700); pg.screenshot(path=out+'web_checked.png')
    pg.click('nav button:nth-child(3)'); pg.wait_for_timeout(300); pg.click('#check'); pg.wait_for_timeout(300); pg.wait_for_function("document.getElementById('field').textContent==='signed'",timeout=16000); pg.screenshot(path=out+'web_receipt.png')
    m=b.new_page(viewport={'width':390,'height':844},device_scale_factor=2); m.goto(u); m.wait_for_timeout(2900); m.screenshot(path=out+'web_phone.png',full_page=True)
    print('words on screen:',len(pg.inner_text('body').split()),'| overflow',m.evaluate('document.documentElement.scrollWidth')); print('errors',errs); b.close()
