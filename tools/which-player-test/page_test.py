"""The phone app in a real browser (Chrome, phone-sized), on the PC's own copy of the app ("stand-in") with a
karaoke PC that takes 5 s to say which player it is. OLD vs NEW."""
import json, sys, time
from playwright.sync_api import sync_playwright
LOOK = """() => { const h = s => { const e = document.querySelector(s); return e ? e.hidden || e.offsetParent === null && false : null; };
  const q = document.querySelector("#pkQueue");
  return {addSongBox_hidden: document.querySelector("#pkSearch").hidden, oldFindButton_hidden: document.querySelector("#pkFind").hidden,
          oldBox_hidden: document.querySelector("#pkFrameBox").hidden, stat: document.querySelector("#pkStat").textContent,
          line: q.innerText.replace(/\\n+/g, " | ").slice(0, 200), lineButtons: q.querySelectorAll("button").length}; }"""
out = {}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", args=["--no-sandbox"])
    for name, port in (("OLD", 8101), ("NEW", 8102)):
        pg = b.new_page(viewport={"width": 390, "height": 844})
        errs = []
        pg.on("pageerror", lambda e, errs=errs: errs.append(str(e)[:200]))
        pg.goto("http://127.0.0.1:%d/" % port, wait_until="domcontentloaded")
        pg.wait_for_timeout(9000)
        out[name] = pg.evaluate(LOOK); out[name]["page_errors"] = errs
        pg.close()
    b.close()
print(json.dumps(out, indent=1, ensure_ascii=False))
