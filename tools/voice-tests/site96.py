"""A strict stand-in for the lyrics site: it knows a song only by its plain name and artist."""
import json, sys, urllib.parse
sys.path.insert(0, "/home/claude/research")
from evaljam import songs, truth
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
N = songs()
def rec(i, artist, track, k, timed=True):
    lines = truth(N[k])[0]
    return {"id": i, "trackName": track, "artistName": artist, "duration": round(lines[-1][1] + 6), "instrumental": False,
            "plainLyrics": "\n".join(x for _, _, x in lines),
            "syncedLyrics": "\n".join("[%02d:%05.2f] %s" % (t // 60, t % 60, x) for t, _, x in lines) if timed else None}
KNOWN = [rec(1, "Phil Collins", "In the Air Tonight", 0), rec(2, "Cody Johnson", "I'm Gonna Love You", 2, timed=False),
         rec(3, "Johnny Cash", "Ring of Fire", 4), rec(4, "Dolly Parton", "Jolene", 5),
         rec(5, "Zach Bryan", "Nine", 11)]                      # a different song the loose search will also turn up
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        g = lambda k: (q.get(k) or [""])[0].strip().lower()
        rows = [r for r in KNOWN if (g("track_name") == r["trackName"].lower() and g("artist_name") == r["artistName"].lower())
                or g("q") == f"{r['artistName']} {r['trackName']}".lower()]
        open("/tmp/b96/site.log", "a").write(urllib.parse.unquote_plus(self.path)[:110] + " -> %d record(s)\n" % len(rows))
        b = json.dumps(rows).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
ThreadingHTTPServer(("127.0.0.1", 5598), H).serve_forever()
