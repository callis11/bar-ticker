"""What happened to each song of the made-up library, scored against the hand-made times."""
import json, os, sys, urllib.request
sys.path.insert(0, "/home/claude/research")
from evaljam import songs, truth
N = songs()
meta = json.load(open("/tmp/b96/meta.json"))
try:
    st = json.load(urllib.request.urlopen("http://127.0.0.1:5557/status?grades=1", timeout=30))
except Exception as e:
    st = {}; print("word finder not answering:", e)
rows = {r["file"]: r for r in ((st.get("grades") or {}).get("worst") or [])}
bw = (st.get("voice") or {}).get("borrow") or {}
print("report card:", {k: bw.get(k) for k in ("on", "fixed", "from", "left", "running")}, "| sing-alongs", (st.get("grades") or {}).get("kinds", {}).get("sing"))
for tag in sorted(meta):
    m = meta[tag]
    p = f"/tmp/b96/pc/words-cache/{m['key']}.json"
    c = json.load(open(p))
    L = truth(N[m["k"]])[0]
    mine = c.get("lines") or []
    # score: each of our lines against the nearest true line with the same words
    import re
    nrm = lambda x: re.sub(r"[^a-z0-9 ]+", "", x.lower()).strip()
    d = []
    for t, x in mine:
        same = [abs((tt - m["cut"]) - (t + 0.15)) for tt, _, xx in L if nrm(xx) == nrm(x)]
        if same:
            d.append(min(same))
    on = f"{100 * sum(1 for x in d if x <= 0.4) / len(d):5.1f}% of {len(d)} lines on time" if d else "   -"
    b = c.get("bw") or {}
    print(f"{tag} {m['base'][:46]:46s} status={c.get('status'):5s} lines={len(mine):3d} {on:30s} from={str(c.get('words_from') or (c.get('borrowed') or {}).get('from') or '-'):11s} "
          f"left_out={(c.get('borrowed') or {}).get('left_out')} | bw: did={b.get('did')!r} tries={[(x['from'], x.get('sure'), x.get('ok')) for x in b.get('tried') or []]} {('why: ' + b['why'][:110]) if b.get('why') else ''}")
if "-c" in sys.argv:
    for r in bw.get("couldnt") or []:
        print("  couldn't fix:", r["title"], "|", r["why"])
    for r in bw.get("songs") or []:
        print("  fixed:", r)
