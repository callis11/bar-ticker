"""A stand-in for the lyrics site: /api/search answers from the test songs' own words (their real times left out for
some, as the site does), the wrong song for one, and nothing for another."""
import json, sys, urllib.parse
sys.path.insert(0, "/home/claude/research")
from evaljam import songs, truth
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
N = songs()
def rec(k, i, timed=False, words_of=None):
    lines, _ = truth(N[words_of if words_of is not None else k])
    artist, track = N[k].replace("_", " ").split(" - ", 1) if " - " in N[k].replace("_", " ") else ("", N[k])
    plain = "[Verse 1]\n" + "\n".join(x for _, _, x in lines[:10]) + "\n\n[Chorus]\n" + "\n".join(x for _, _, x in lines[10:])
    return {"id": i, "trackName": track, "artistName": artist, "duration": lines[-1][1], "instrumental": False, "plainLyrics": plain,
            "syncedLyrics": "\n".join("[%02d:%05.2f] %s" % (t // 60, t % 60, x) for t, _, x in lines) if timed else None}
TABLE = {6: [rec(6, 601)], 7: [rec(7, 701, words_of=9), rec(7, 702)], 8: [rec(8, 801, timed=True)], 9: [rec(9, 901, words_of=3)], 13: []}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        q = urllib.parse.unquote_plus(self.path).lower()
        rows = []
        for k, v in TABLE.items():
            track = N[k].replace("_", " ").lower().split(" - ", 1)[1].strip()
            if track in q:
                rows = v
        open("/tmp/l88/site.log", "a").write(self.path[:120] + " -> %d record(s)\n" % len(rows))
        b = json.dumps(rows).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
ThreadingHTTPServer(("127.0.0.1", 5598), H).serve_forever()
