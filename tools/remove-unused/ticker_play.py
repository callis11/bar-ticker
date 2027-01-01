"""The ticker's guests' page (play.html): the admin PIN box and the place name were a travelling player's, and the
"a PC is standing in" switch was a karaoke PC's. Neither is ever this page now (the PCs have their own).
fold.js then folds the checks in the script.      python3 ticker_play.py IN.html OUT.html"""
import sys
src, dst = sys.argv[1], sys.argv[2]
s = open(src, encoding="utf-8").read()
def sub(old, new, count=1):
    global s
    assert s.count(old) == count, "%d of %r" % (s.count(old), old[:90])
    s = s.replace(old, new)
def region(start, end, new=None):
    global s
    lines = s.split("\n")
    a = [i for i, l in enumerate(lines) if start in l]
    assert len(a) == 1, "%d lines with %r" % (len(a), start[:90])
    b = next(i for i in range(a[0], len(lines)) if end in lines[i])
    lines[a[0]:b + 1] = new.split("\n") if new is not None else []
    s = "\n".join(lines)
sub('<button data-v="admin" id="swAdmin">🔒 Admin</button>', '')
region('<div id="pinBox" hidden>', '<p id="pinErr"></p>')
sub('if (!b) return; if (b.dataset.v === "admin") adminOpen(); else setView(b.dataset.v); };', 'if (!b) return; setView(b.dataset.v); };')
region('// ---- 🔒 Admin (a travelling player, "Karaoke Go")', '$("#pinNo").onclick = () => { $("#pinBox").hidden = true; };')
sub('const PLACE = document.body.dataset.place || "Basement";       // a travelling player has its own name and its own Top 10', 'const PLACE = "Basement";')
sub('if (/[?&]admin=1/.test(location.search) && document.body.classList.contains("traveller")) adminOpen();\n', '')
body = s.split("</style>")[-1]
for bad in ("adminOpen", "adminGo", "pinBox", "swAdmin", "/api/admin\""):
    assert bad not in body, (bad, [l[:120] for l in body.split("\n") if bad in l][:3])
open(dst, "w", encoding="utf-8", newline="\n").write(s)
print("guests' page markup step done")
