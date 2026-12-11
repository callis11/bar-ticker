import json, sys, time
from playwright.sync_api import sync_playwright
def show(name, body):
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 390, "height": 844})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.route("**/api/wf*", lambda r: r.fulfill(status=200, content_type="application/json", body=body))
        pg.goto("http://localhost:8097/", wait_until="domcontentloaded")
        pg.wait_for_timeout(2500)
        pg.evaluate("() => { document.querySelector('#pkCards').open = true; }")
        pg.wait_for_timeout(1500)
        pg.evaluate("() => document.querySelectorAll('#pkCardsBody details').forEach(d => d.open = true)")
        boxes = pg.evaluate("() => [...document.querySelectorAll('#pkCardsBody .revBox')].map(x => x.innerText)")
        print("=====", name, "| boxes:", len(boxes), "| page errors:", errs[:2])
        for t in boxes[-1:]:
            print("  " + "\n  ".join(x.strip() for x in t.split("\n") if x.strip()))
        b.close()
show("five heard songs, all checked", open("/tmp/l88/status90.json").read())
show("the lyrics site not answering", open("/tmp/l88/status90b.json").read())
j = json.load(open("/tmp/l88/status90.json")); j["voice"]["plain"] = {"on": True, "heard": 0, "left": 0, "looked": 0, "found": 0, "good": 0, "timed": 0, "missing": None, "songs": [], "waiting": 0}
show("no heard songs at all", json.dumps(j))
j["voice"].pop("plain"); show("an older word finder (no lyrics check)", json.dumps(j))
