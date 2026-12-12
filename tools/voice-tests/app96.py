"""The app's report cards with the borrowed-words box, in a real browser, from a saved /status?grades=1 answer."""
import json, sys
from playwright.sync_api import sync_playwright
def show(name, body):
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 390, "height": 844})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.route("**/api/wf*", lambda r: r.fulfill(status=200, content_type="application/json", body=body))
        pg.goto("http://localhost:8096/", wait_until="domcontentloaded")
        pg.wait_for_timeout(2500)
        pg.evaluate("() => { document.querySelector('#pkCards').open = true; }")
        pg.wait_for_timeout(1500)
        pg.evaluate("() => document.querySelectorAll('#pkCardsBody details').forEach(d => d.open = true)")
        boxes = pg.evaluate("() => [...document.querySelectorAll('#pkCardsBody .revBox')].map(x => x.innerText)")
        rows = pg.evaluate("() => [...document.querySelectorAll('#pkCardsBody .cardRow .crT')].map(x => x.innerText)")
        print("=====", name, "| boxes:", len(boxes), "| page errors:", errs[:2])
        for t in boxes:
            if "borrowed" in t.lower():
                print("  " + "\n  ".join(x.strip() for x in t.split("\n") if x.strip()))
        for r in rows[:5]:
            print("  row:", " | ".join(x.strip() for x in r.split("\n") if x.strip())[:150])
        b.close()
body = open("/tmp/b96/status96.json").read()
show("the made-up library after the run", body)
j = json.loads(body); j["voice"].pop("borrow"); show("an older word finder (no borrowed-words box)", json.dumps(j))
