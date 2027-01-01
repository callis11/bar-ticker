"""The left-open white box: the app is on the old view (a plain PiKaraoke), the old search box is opened, then the
app learns the player is Bar Karaoke. NEW page: the box closes. OLD page: it stays, with no button to close it."""
import json, urllib.request
from playwright.sync_api import sync_playwright
def post(port, body):
    r = urllib.request.Request("http://127.0.0.1:%d/api/karaoke" % port, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    urllib.request.urlopen(r, timeout=10).read()
LOOK = """() => ({addSongBox_hidden: document.querySelector("#pkSearch").hidden, oldFindButton_hidden: document.querySelector("#pkFind").hidden,
                  oldFindButton_text: document.querySelector("#pkFind").textContent, whiteBox_hidden: document.querySelector("#pkFrameBox").hidden,
                  stat: document.querySelector("#pkStat").textContent})"""
out = {}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", args=["--no-sandbox"])
    for name, port in (("OLD page", 8115), ("NEW page", 8114)):
        pg = b.new_page(viewport={"width": 390, "height": 844})
        pg.goto("http://127.0.0.1:%d/" % port, wait_until="domcontentloaded"); pg.wait_for_timeout(7000)
        pg.evaluate("""() => document.querySelector("#pkFind").click()"""); pg.wait_for_timeout(500)
        step1 = pg.evaluate(LOOK)
        post(port, {"action": "pk_url", "url": "http://127.0.0.1:5561"})      # the player turns out to be Bar Karaoke
        pg.wait_for_timeout(12000)
        out[name] = {"1 old view, box opened": step1, "2 after the app knows the player": pg.evaluate(LOOK)}
        pg.close()
    b.close()
print(json.dumps(out, indent=1, ensure_ascii=False))
