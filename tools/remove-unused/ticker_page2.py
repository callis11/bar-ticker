"""The ticker's app page, last step: what the tools leave behind (a function whose whole body went, comments about
code that is gone), by exact, asserted edits.      python3 ticker_page2.py IN.html OUT.html"""
import sys
src, dst = sys.argv[1], sys.argv[2]
s = open(src, encoding="utf-8").read()
def sub(old, new, count=1):
    global s
    assert s.count(old) == count, "%d of %r" % (s.count(old), old[:90])
    s = s.replace(old, new)
def region(start, end, new=None):
    """Replace from the line that has `start` through the line that has `end`."""
    global s
    lines = s.split("\n")
    a = [i for i, l in enumerate(lines) if start in l]
    assert len(a) == 1, "%d lines with %r" % (len(a), start[:90])
    b = next(i for i in range(a[0], len(lines)) if end in lines[i])
    lines[a[0]:b + 1] = new.split("\n") if new is not None else []
    s = "\n".join(lines)
sub('''    if (r.status === 403 && j.admin) { location.href = "/play?admin=1"; throw new Error(j.error); }   // a travelling player: the 12 hours are up\n''', '')
region("    const url = (pk.url || \"\").replace(/\\/+$/, \"\");", "    // a white box with no button to close it, once the app knew the player again)")
region("  // ---- where this app is running: the basement, or a travelling player with its own name", "  // ---- 🖥️ this PC's own sound (a PC on its own)")
sub('''    $("#outBox").hidden = !(mode === "pikaraoke" || mode === "jukebox");   // (a PC on its own has this in its volume card)''', '''    $("#outBox").hidden = !(mode === "pikaraoke" || mode === "jukebox");''')
region("  // Karaoke Go's health, one line on its admin page", "  // page keeps asking for the version until it changes (failed asks in between are expected).")
region("    // on Karaoke Go (or any PC standing in) this page's own app serves the remote", "    // refuses /remote and its typing from anyone else there: barkaoke 156)")
region("  // ---- 📶 Karaoke Go's Wi-Fi (barkaoke 142+)", "  // ---- 📶 Karaoke Go's Wi-Fi (barkaoke 142+)")
sub('''  // Karaoke with the PC's sound going out HDMI: the TV's own volume does it, so no PC volume box here (Andrew, Dec 14:
  // "If karaoke and 3.5 give pc volume on music tab otherwise I think tv will take care of it"). A PC on its own keeps it.''', '''  // Karaoke with the PC's sound going out HDMI: the TV's own volume does it, so no PC volume box here (Andrew, Dec 14:
  // "If karaoke and 3.5 give pc volume on music tab otherwise I think tv will take care of it").''')
body = s.split("</style>")[-1]
for bad in ("goHealth", "pc_info", "pc_update", "pc_wifi", "/api/admin", "placeName", 'contains("standin")', 'contains("traveller")', "standing in", "pkFrameBox", "pkFind\"", "#pkOpen", "#pkHttps"):
    assert bad not in body, (bad, [l[:120] for l in body.split("\n") if bad in l][:3])
open(dst, "w", encoding="utf-8", newline="\n").write(s)
print("hand step done: %d lines" % s.count("\n"))
