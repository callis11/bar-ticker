"""What every tab of the ticker's app shows, in both views (Simple, Everything): each element on screen, its box and
colours, the text, the buttons.      python3 tabs_snap.py BASE OUT.json"""
import json, sys
from playwright.sync_api import sync_playwright
base, out = sys.argv[1], sys.argv[2]
LOOK = open("/tmp/r5/snap.py").read().split('LOOK = """')[1].split('"""')[0]
res = {}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", args=["--no-sandbox"])
    for view in ("simple", "all"):
        ctx = b.new_context(viewport={"width": 390, "height": 844})
        ctx.add_init_script('try { localStorage.setItem("view", "%s"); } catch (e) {}' % view)
        pg = ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
        pg.goto(base + "/", wait_until="domcontentloaded"); pg.wait_for_timeout(5000)
        tabs = pg.evaluate("""() => [...document.querySelectorAll('#tabs button')].filter(b => b.getClientRects().length).map(b => b.dataset.mode)""")
        for tab in tabs:
            pg.evaluate("""t => document.querySelector('#tabs button[data-mode="' + t + '"]').click()""", tab); pg.wait_for_timeout(2500)
            d = pg.evaluate(LOOK); pg.wait_for_timeout(1500); d = pg.evaluate(LOOK)
            d["errors"] = list(errs); res[view + "/" + tab] = d
            print(view, tab, "| on screen:", sum(d["ids"].values()), "of", len(d["ids"]), "| elements:", len(d["all"]), "| errors:", len(errs)); sys.stdout.flush()
        ctx.close()
    b.close()
json.dump(res, open(out, "w"), ensure_ascii=False)
