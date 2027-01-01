"""The ticker's app page (index.html), step 2 of its clean-up: the markup that only showed when this page ran on a
karaoke PC ("stand-in") or on a travelling player, and the old plain-PiKaraoke search box. (Step 1, fold.js, has
already folded the script's checks; drop_parts.py then removes the boxes and the statements that only served them.)
    python3 ticker_page.py IN.html OUT.html"""
import re, sys
src, dst = sys.argv[1], sys.argv[2]
s = open(src, encoding="utf-8").read()
def sub(old, new, count=1):
    global s
    assert s.count(old) == count, "%d of %r" % (s.count(old), old[:90])
    s = s.replace(old, new)
# shown everywhere but on a stand-in = always, on the ticker: the marker classes go, the elements stay
sub('<p class="hint noStandin" style="margin:0 0 10px">', '<p class="hint" style="margin:0 0 10px">')
sub('<div class="lbl noStandin" style="margin:0 0 6px">On the ticker while they sing</div>', '<div class="lbl" style="margin:0 0 6px">On the ticker while they sing</div>')
sub('<div class="lbl homeOnly" style="margin:0 0 6px">', '<div class="lbl" style="margin:0 0 6px">')
n = len(re.findall(r'📺 Join screen on <span class="noStandin">ticker</span><span class="standinOnly" style="display:none">the TV</span>', s))
assert n == 1, n
s = s.replace('📺 Join screen on <span class="noStandin">ticker</span><span class="standinOnly" style="display:none">the TV</span>', '📺 Join screen on ticker')
# the place is always the basement here (a travelling player had its own name)
sub('const PLACE = document.body.dataset.place || "Basement";      // "Basement", or a travelling player\'s own name ("Karaoke Go")', 'const PLACE = "Basement";')
sub('<span class="placeName">Basement</span>', 'Basement', s.count('<span class="placeName">Basement</span>'))
left = re.findall(r'noStandin|homeOnly|placeName"', s.split("</style>")[-1].split("<script>")[0])
assert not left, left
open(dst, "w", encoding="utf-8", newline="\n").write(s)
print("markup step done")
