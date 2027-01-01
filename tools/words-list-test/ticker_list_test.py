"""'Words were off' on the TICKER's own app (the basement with the ticker on): the ticker's real program with a pretend
display, the real player, the real word finder's list (its video work stood in for). In Chrome at phone size."""
import json, sys, time, urllib.request
from playwright.sync_api import sync_playwright
PC, APP, WF = "http://127.0.0.1:5555", "http://127.0.0.1:8201", "http://127.0.0.1:5556"
def get(u, body=None, t=15):
    req = urllib.request.Request(u, data=json.dumps(body).encode() if body is not None else None, headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=t) as r: return json.loads(r.read() or b"null")
res = []
def check(name, cond, show=""):
    res.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name + (("  -> " + str(show)[:170]) if show != "" else "")); sys.stdout.flush()
def wait(fn, secs=40, every=1.0):
    t0 = time.time()
    while time.time() - t0 < secs:
        try:
            v = fn()
            if v: return v
        except Exception: pass
        time.sleep(every)
    return None
for who, yt, title in (("Andrew", "ZBnineBall01", "Zach Bryan - Nine Ball (Official Music Video)"), ("Tristan", "MBT3amVideo1", "Matchbox Twenty - 3AM (Official Music Video)")):
    get(PC + "/api/add", {"who": who, "yt": yt, "title": title, "kind": "video", "channel": "x", "dur": 90})
now = wait(lambda: (get(PC + "/now_playing") or {}).get("now_playing"), 90)
check("the karaoke PC is playing the song", now, now)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.goto(APP + "/", wait_until="domcontentloaded"); pg.wait_for_timeout(3000)
    T = lambda sel: pg.evaluate("s => { const e = document.querySelector(s); return e ? e.innerText : null; }", sel)
    vis = lambda sel: pg.evaluate("s => { const e = document.querySelector(s); return !!e && e.getClientRects().length > 0; }", sel)
    pg.evaluate("""() => { const t = document.querySelector('#tabs button[data-mode="sing"]'); if (t) t.click(); }"""); pg.wait_for_timeout(1500)
    check("the ticker's own page (not a PC's)", "standin" not in (pg.evaluate("() => document.body.className") or ""), pg.evaluate("() => document.title + ' | ' + document.body.className"))
    ok = wait(lambda: vis("#pkOff"), 25)
    check("the Music tab shows the song with its Words were off button", ok, T("#pkTitle"))
    check("the list is hidden while nothing is reported", not vis("#rpBox"))
    wait(lambda: (T("#pkGrade") or "").strip(), 20)
    pg.click("#pkOff"); pg.wait_for_timeout(1500)
    check("tapping Words were off says it is on the list", "On the list" in (T("#toast") or ""), T("#toast"))
    row = wait(lambda: vis("#rpBox") and T("#rpSum"), 12)
    check("the list appears on the ticker's app", row, row)
    rows = get(WF + "/reports")
    check("the word finder has the row, marked as from the basement", rows["rows"] and rows["rows"][0]["from"] == ["Basement"], (rows["rows"] or [{}])[0].get("from"))
    t2 = wait(lambda: get(APP + "/api/wf?reports=1")["rows"][0]["needs_you"] and get(APP + "/api/wf?reports=1")["rows"][0]["say"], 40)
    check("redone by the arcade PC, read through the ticker", t2 and "arcade PC" in t2, t2)
    pg.reload(wait_until="domcontentloaded"); pg.wait_for_timeout(2500)
    pg.evaluate("""() => { const t = document.querySelector('#tabs button[data-mode="sing"]'); if (t) t.click(); }""")
    wait(lambda: vis("#rpBox"), 20); pg.evaluate("() => { document.querySelector('#rpBox').open = true; document.querySelector('#rpBox').scrollIntoView({block: 'center'}); }"); pg.wait_for_timeout(700)
    say = lambda: (T("#rpBody") or "").replace("\n", " ")
    check("the row waits with Fixed / Still off", "Fixed" in say() and "Still off" in say() and "1 to check" in (T("#rpSum") or ""), (T("#rpSum") or "") + " | " + say()[:110])
    pg.screenshot(path="/tmp/bt/ticker-list.png")
    pg.click('#rpBody button[data-rp="off"]'); pg.wait_for_timeout(1500)
    check("Still off sends it round again the slow way", "slow and careful" in say(), say()[:120])
    pg.click('#rpBody button[data-rp="drop"]'); pg.wait_for_timeout(1500)
    check("✕ takes it off the list", get(WF + "/reports")["open"] == 0, T("#rpSum"))
    check("no page errors", not errs, errs[:2])
    b.close()
print("%d of %d passed" % (sum(res), len(res)))
