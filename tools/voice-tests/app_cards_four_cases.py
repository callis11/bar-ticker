import sys, time
from playwright.sync_api import sync_playwright
def run(name, setup, wait=60):
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 390, "height": 844})
        reqs, errs = [], []
        pg.on("request", lambda r: reqs.append(r.url.replace("http://", "")) if ("/api/wf" in r.url or ":5556" in r.url) else None)
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        setup(pg)
        pg.goto("http://localhost:8099/", wait_until="domcontentloaded")
        time.sleep(3)
        t0 = time.time()
        pg.evaluate("() => { document.querySelector('#pkCards').open = true; }")
        first = None
        while time.time() - t0 < wait:
            time.sleep(0.25)
            t = pg.evaluate("() => document.querySelector('#pkCardsBody').innerText")
            first = first or t
            if not t.startswith("Loading"):
                break
        print("== %s (%.1f s)\n   asked: %s\n   page errors: %s\n   first shown: %s\n   then: %s" % (name, time.time() - t0, reqs, errs[:2], first[:60], " / ".join(x.strip() for x in t.split("\n") if x.strip())[:230]))
        redo = pg.query_selector("button[data-redo]")
        if redo:
            n = len(reqs); pg.evaluate("b => b.click()", redo); pg.wait_for_timeout(2500)
            print("   Redo button: asked %s -> button now says %r" % (reqs[n:], pg.evaluate("b => b.textContent", redo)))
        b.close()
run("1. new ticker (the usual case)", lambda pg: None)
run("2. old ticker without the new route", lambda pg: pg.route("**/api/wf*", lambda r: r.fulfill(status=404, body="Not found")))
def both(pg):
    pg.route("**/api/wf*", lambda r: r.fulfill(status=502, content_type="application/json", body='{"error": "the karaoke PC\'s word finder didn\'t answer: timed out"}'))
    pg.route("**:5556/**", lambda r: r.abort())
run("3. PC not answering either way", both)
def hang(pg):
    pg.route("**/api/wf*", lambda r: None)       # never answered
    pg.route("**:5556/**", lambda r: None)
run("4. both ways hang (the old endless Loading)", hang)
