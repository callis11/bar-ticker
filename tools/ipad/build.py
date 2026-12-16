#!/usr/bin/env python3
"""Make the old-iPad copies of the phone pages (iOS 12, Safari 12: the iPad mini 2 and others stuck on iOS 12).

    python3 tools/ipad/build.py          # writes ipad.html and ipad-play.html next to index.html

The real pages (index.html, play.html) are NOT changed. This reads them, runs every inline <script> through
esbuild with target safari12 (it rewrites the newer syntax Safari 12 can't read, like ?? and ?., into the
older form that does the same thing), points the links between the two pages at the iPad copies, and writes:
    ipad.html       the control app      -> http://192.168.5.0/ipad       (or ticker.local/ipad)
    ipad-play.html  the guest page       -> http://192.168.5.0/ipad-play
They sit in the repo's top folder (not in a folder) so "fonts/...", "icon-32.png" etc. still resolve.

Needs Node (npx downloads esbuild 0.24.2 the first time). The Pi doesn't build these: they're built where
the code is changed and pushed with it, so rerun this after any change to index.html or play.html.
`--check` exits 1 if the copies are out of date (for a test or a hook).
"""
import json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
ESBUILD = ["npx", "--yes", "esbuild@0.24.2"]
SCRIPT = re.compile(r"(<script>)(.*?)(</script>)", re.S)

def down(js):
    """One inline script -> Safari 12 syntax. Not bundled or minified, so it stays readable."""
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(js)
        name = f.name
    try:
        r = subprocess.run(ESBUILD + [name, "--target=safari12", "--charset=utf8", "--log-level=error"],
                           capture_output=True, text=True, encoding="utf-8")
    finally:
        os.unlink(name)
    if r.returncode:
        sys.exit("esbuild failed:\n" + r.stderr)
    return r.stdout

def build(src, swaps):
    page = open(os.path.join(ROOT, src), encoding="utf-8").read()
    page = SCRIPT.sub(lambda m: m.group(1) + "\n" + down(m.group(2)) + m.group(3), page)
    for a, b in swaps:
        if a not in page:
            sys.exit(f"{src}: expected to find {a!r} (the page changed; update tools/ipad/build.py)")
        page = page.replace(a, b)
    note = "<!-- OLD-iPAD COPY made by tools/ipad/build.py from %s. Don't edit: change %s and rerun the build. -->\n" % (src, src)
    return page.replace("<head>", "<head>\n" + note, 1)

# Shared-iPad reset: forgets this guest's name and trivia player id and goes back to the start of the page.
# Plain ES5 so Safari 12 reads it as written. The old player stays in a running trivia game (score kept).
NEXT_PERSON = """<style>
  #ipadNext { margin-left:8px; background:#2ecc71; color:#06210f; border:0; border-radius:20px; padding:8px 14px;
              font:inherit; font-size:15px; font-weight:700; white-space:nowrap; }
</style>
<script>
(function () {
  var b = document.getElementById("ipadNext");
  if (!b) return;
  b.onclick = function () {
    var who = "";
    try { who = localStorage.getItem("trivia_name") || ""; } catch (e) {}
    if (!confirm(who ? "Done, " + who + "? Clear your name for the next person." : "Start fresh for the next person?")) return;
    try { ["trivia_pid", "trivia_name", "play_view", "idea_tab"].forEach(function (k) { localStorage.removeItem(k); }); } catch (e) {}
    location.replace(location.pathname);
  };
})();
</script>
"""

def pages():
    return {
        "ipad.html": build("index.html", [
            ('href="/play"', 'href="/ipad-play"'),
            ('location.href = "/play?admin=1"', 'location.href = "/ipad-play?admin=1"'),
            ('<title>Bar Ticker</title>', '<title>Ticker iPad</title>'),
            ('<link rel="manifest" href="manifest.json">', '<link rel="manifest" href="/ipad-manifest.json">'),
            ('apple-mobile-web-app-title" content="Bar Ticker"', 'apple-mobile-web-app-title" content="Ticker iPad"'),
        ]),
        "ipad-play.html": build("play.html", [
            ('location.href = "/"', 'location.href = "/ipad"'),
            ('<link rel="manifest" href="/play-manifest.json">', '<link rel="manifest" href="/ipad-play-manifest.json">'),
            # iPad only: one shared iPad, guests take turns, so a big "Next person" button that forgets the name
            ('<div class="pill" id="me" hidden></div></div>',
             '<div class="pill" id="me" hidden></div><button id="ipadNext" type="button">&#128100; Next person</button></div>'),
            ('</body>', NEXT_PERSON + '</body>'),
        ]),
    }

def manifest(src, start, name):
    m = json.load(open(os.path.join(ROOT, src), encoding="utf-8"))
    m["start_url"] = start
    m["short_name"] = name
    m["icons"] = [dict(i, src="/" + i["src"].lstrip("/")) for i in m.get("icons", [])]
    return json.dumps(m, indent=1, ensure_ascii=False) + "\n"

if __name__ == "__main__":
    out = pages()
    out["ipad-manifest.json"] = manifest("manifest.json", "/ipad", "Ticker iPad")
    out["ipad-play-manifest.json"] = manifest("play-manifest.json", "/ipad-play", "Bar Night")
    stale = [n for n, t in out.items()
             if not os.path.exists(os.path.join(ROOT, n)) or open(os.path.join(ROOT, n), encoding="utf-8").read() != t]
    if "--check" in sys.argv:
        print("out of date: " + ", ".join(stale) if stale else "iPad copies are up to date")
        sys.exit(1 if stale else 0)
    for n, t in out.items():
        with open(os.path.join(ROOT, n), "w", encoding="utf-8", newline="\n") as f:
            f.write(t)
        print(f"wrote {n} ({len(t):,} bytes)")
