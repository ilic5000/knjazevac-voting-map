#!/usr/bin/env python3
"""Open index.html in a headless browser, test it, and take the README screenshots.

    pip install playwright && playwright install chromium
    python3 tools/check.py                         test only
    python3 tools/check.py --shots "Street 12"     also write docs/overview.png, town.png and house.png
"""
import argparse, json, pathlib, sys
from playwright.sync_api import sync_playwright

for _s in (sys.stdout, sys.stderr):              # Windows consoles may not default to UTF-8
    _s.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(__file__).resolve().parent.parent
a = argparse.ArgumentParser()
a.add_argument("--shots", metavar="ADDRESS")
a.add_argument("--browser", help="path of an installed Chrome or Chromium")
o = a.parse_args()
raw = (ROOT / "map-data.js").read_text(encoding="utf-8")
cfg = json.loads(raw[raw.index("=") + 1:].rstrip().rstrip(";"))[0][1]
bad = []


def expect(what, ok):
    print("ok  " if ok else "FAIL", what)
    if not ok:
        bad.append(what)


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=o.browser, args=["--no-sandbox"])
    pg = b.new_page(viewport={"width": 1280, "height": 800})
    errors, outside = [], []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("request", lambda r: outside.append(r.url) if not r.url.startswith(("file:", "data:", "blob:")) else None)
    pg.goto((ROOT / "index.html").as_uri())
    pg.wait_for_selector(".st", timeout=30000)
    pg.wait_for_timeout(1500)
    expect(f"{cfg['n']} stations listed", pg.locator(".st").count() == cfg["n"])
    if o.shots:
        (ROOT / "docs").mkdir(exist_ok=True)
        pg.screenshot(path=ROOT / "docs/overview.png")
        pg.click("#ztown")
        pg.wait_for_timeout(2000)
        pg.screenshot(path=ROOT / "docs/town.png")
    for q in ([o.shots] if o.shots else cfg["examples"]):
        if pg.is_visible("#x"):
            pg.click("#x")                       # no leftover card from the previous search
        pg.fill("#q", q)
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(1500)
        expect(f"search finds {q}: " + (" / ".join(pg.inner_text("#info").split("\n")[:3]) if pg.is_visible("#info") else "nothing"),
               pg.is_visible("#info") and pg.inner_text("#info .no") not in ("", "–"))
        if o.shots:
            pg.screenshot(path=ROOT / "docs/house.png")
    pg.click("#act button")
    expect("a visit pin appears", pg.locator(".vp").count() == 1)
    pg.reload()
    pg.wait_for_selector(".st")
    expect("the pin is still there after reopening", pg.locator(".vp").count() == 1)
    for l in ("sr-Latn", "en", "sr"):
        pg.click(f'.lang [data-l="{l}"]')
        expect(f"title in {l}: {pg.title()}", bool(pg.title()))
    pg.set_viewport_size({"width": 390, "height": 844})
    expect("fits a phone screen", pg.evaluate("document.documentElement.scrollWidth") <= 390)
    expect("nothing is loaded from the internet", not outside)
    expect("no script errors " + "; ".join(errors), not errors)
    b.close()
sys.exit(bool(bad))
