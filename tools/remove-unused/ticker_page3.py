"""The ticker's app page, the very last step: six small things the page checker (lint.js) still pointed at after the
clean-up, all older than it. Each is set and never read, or asks for a box the page doesn't have.
    python3 ticker_page3.py IN.html OUT.html"""
import sys
src, dst = sys.argv[1], sys.argv[2]
s = open(src, encoding="utf-8").read()
def sub(old, new, count=1):
    global s
    assert s.count(old) == count, "%d of %r" % (s.count(old), old[:90])
    s = s.replace(old, new)
# the sign preview: two counters and a note that were set and never read
sub('  let cards = [], cardI = 0, cardT0 = performance.now();\n', '  let cards = [];\n')
sub('  let msg = null, last = performance.now(), seen = "", showInter = null, showN = 0, showT0 = 0;\n', '  let last = performance.now(), seen = "", showInter = null, showN = 0, showT0 = 0;\n')
sub('if (key !== seen) { seen = key; x = W; msg = null; heldRun = null; buildStrip(); cardI = 0; cardT0 = now; inter = null;', 'if (key !== seen) { seen = key; x = W; heldRun = null; buildStrip(); inter = null;')
# buttons the page no longer has (#fit, #homeBright): the lines that looked for them found nothing
sub('  document.querySelectorAll("#fit button").forEach(b => b.classList.toggle("on", b.dataset.fit === S.fit));\n', '')
sub('    document.querySelectorAll("#homeBright button").forEach(b => b.classList.toggle("on", Math.abs(+b.dataset.b - (S.brightness || 0)) < 15));\n', '')
sub('  if ($("#homeBright")) $("#homeBright").onclick = e => { const b = e.target.closest("button"); if (b) save({brightness: +b.dataset.b}, `Brightness ${b.dataset.b}%`); };\n', '')
open(dst, "w", encoding="utf-8", newline="\n").write(s)
print("last step done: %d lines" % s.count("\n"))
