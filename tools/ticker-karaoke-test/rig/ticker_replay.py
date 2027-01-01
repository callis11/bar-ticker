"""Does the ticker's app still SEND the same things? Opens the app in Chrome (Everything view), goes through every
tab and presses every control on it. What the page reads (GET) comes from the real program; what it would SEND
(POST) is written down and NOT sent on (it is answered with the program's current answer for that address), so no
setting really changes and nothing restarts.      python3 ticker_replay.py BASE OUT.json      then:  cmp A.json B.json"""
import json, sys, urllib.parse, urllib.request
SKIP_TEXT = ("Sign in", "Connect Spotify")


def run(base, out):
    from playwright.sync_api import sync_playwright
    sent, errs, pressed = [], [], []
    def handle(route, req):
        u = urllib.parse.urlparse(req.url)
        if req.method == "GET":
            return route.continue_()
        try: body = json.loads(req.post_data or "null")
        except Exception: body = (req.post_data or "")[:80]
        sent.append([u.path, body])
        try:
            ans = urllib.request.urlopen(base + u.path, timeout=8).read()
        except Exception:
            ans = b"{}"
        route.fulfill(status=200, content_type="application/json", body=ans)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 390, "height": 844})
        ctx.add_init_script('try { localStorage.setItem("view", "all"); } catch (e) {} Math.random = (() => { let s = 7; return () => (s = (s * 16807) % 2147483647) / 2147483647; })();')
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.on("dialog", lambda d: d.accept())
        pg.route("**/api/**", handle)
        pg.goto(base + "/", wait_until="domcontentloaded"); pg.wait_for_timeout(5000)
        tabs = pg.evaluate("""() => [...document.querySelectorAll('#tabs button')].filter(b => b.getClientRects().length).map(b => b.dataset.mode)""")
        for tab in tabs:
            for rnd in (1, 2):
                pg.evaluate("""t => document.querySelector('#tabs button[data-mode="' + t + '"]').click()""", tab); pg.wait_for_timeout(1200)
                pressed.append("== " + tab + " " + str(rnd)); sent.append(["== " + tab + " " + str(rnd), None])
                els = pg.query_selector_all(".panel.on summary, .panel.on button, .panel.on input[type=checkbox], .panel.on input[type=range], .panel.on select")
                for el in els:
                    try:
                        tag = el.evaluate("e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + ':' + (e.innerText || e.value || '').trim().replace(/\\s+/g, ' ').slice(0, 24))")
                        if not el.is_visible() or any(t in tag for t in SKIP_TEXT): continue
                        kind = el.evaluate("e => e.tagName === 'SELECT' ? 'select' : e.type === 'range' ? 'range' : 'click'")
                        if kind == "range":
                            el.evaluate("e => { e.value = 37; e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})); }")
                        elif kind == "select":
                            el.evaluate("e => { e.selectedIndex = Math.min(1, e.options.length - 1); e.dispatchEvent(new Event('change', {bubbles: true})); }")
                        else:
                            el.click(timeout=1200)
                        pressed.append(tag); pg.wait_for_timeout(380)
                        if pg.url.rstrip("/") != base.rstrip("/") and "/?" not in pg.url:      # a control that leaves the page: back again
                            pg.goto(base + "/", wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
                            pg.evaluate("""t => document.querySelector('#tabs button[data-mode="' + t + '"]').click()""", tab)
                    except Exception as x:
                        pressed.append("(couldn't press) " + str(x).split("\n")[0][:30])
            print(tab, "| pressed so far:", len(pressed), "| sent so far:", len(sent), "| page errors:", len(errs)); sys.stdout.flush()
        json.dump({"sent": sent, "pressed": pressed, "errors": errs}, open(out, "w"), indent=1, ensure_ascii=False)
        b.close()


def cmp(a, b):
    import difflib
    A, B = json.load(open(a)), json.load(open(b))
    sa, sb = [json.dumps(x, ensure_ascii=False, sort_keys=True) for x in A["sent"]], [json.dumps(x, ensure_ascii=False, sort_keys=True) for x in B["sent"]]
    d = [l for l in difflib.unified_diff(sa, sb, "before", "after", lineterm="", n=0) if not l.startswith(("---", "+++", "@@"))]
    pd = [l for l in difflib.unified_diff(A["pressed"], B["pressed"], lineterm="", n=0) if not l.startswith(("---", "+++", "@@"))]
    print("pressed: %d before, %d after; lines that differ: %d" % (len(A["pressed"]), len(B["pressed"]), len(pd)))
    for l in pd[:25]: print("   ", l[:120])
    print("sent: %d before, %d after; lines that differ: %d" % (len(sa), len(sb), len(d)))
    for l in d[:40]: print("   ", l[:200])
    print("page errors before:", A["errors"][:3], "| after:", B["errors"][:3])


if __name__ == "__main__":
    {"run": run, "cmp": cmp}[sys.argv[1]](*sys.argv[2:])
