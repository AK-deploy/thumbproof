"""Print docs/writeup.html to docs/thumbproof-writeup.pdf with the browser."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
here = Path(__file__).resolve().parent
with sync_playwright() as p:
    b = p.chromium.launch(); g = b.new_page(); g.goto((here / "writeup.html").as_uri()); g.wait_for_timeout(400)
    over = g.evaluate("[...document.querySelectorAll('.sheet')].map(s=>s.scrollHeight-s.clientHeight)")
    low = g.evaluate("[...document.querySelectorAll('.sheet')].map(s=>{const f=s.querySelector('footer').getBoundingClientRect().top;return Math.round(f-Math.max(...[...s.children].filter(e=>e.tagName!='FOOTER').map(e=>e.getBoundingClientRect().bottom)))})")
    g.pdf(path=str(here / "thumbproof-writeup.pdf"), prefer_css_page_size=True, print_background=True); b.close()
print("overflow", over, "room above footer (px)", low)
