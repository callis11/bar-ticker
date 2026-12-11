"""A strict stand-in for the lyrics site: it only knows a song under its plain name and artist, as the real site does."""
import json, sys, urllib.parse
sys.path.insert(0, "/home/claude/research")
from evaljam import songs, truth
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
N = songs()
def rec(k, i):
    lines, _ = truth(N[k])
    artist, track = N[k].replace("_", " ").split(" - ", 1)
    return {"id": i, "trackName": track.strip(), "artistName": artist.strip(), "duration": round(lines[-1][1] + 5), "instrumental": False,
            "plainLyrics": "\n".join(x for _, _, x in lines),
            "syncedLyrics": "\n".join("[%02d:%05.2f] %s" % (t // 60, t % 60, x) for t, _, x in lines)}
KNOWN = {8: rec(8, 801)}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        g = lambda k: (q.get(k) or [""])[0].strip().lower()
        rows = []
        for k, r in KNOWN.items():
            t, a = r["trackName"].lower(), r["artistName"].lower()
            if (g("track_name") == t and g("artist_name") == a) or g("q") in (f"{a} {t}", f"{a} - {t}"):
                rows = [r]
        open("/tmp/l88/site.log", "a").write(urllib.parse.unquote_plus(self.path)[:110] + " -> %d record(s)\n" % len(rows))
        b = json.dumps(rows).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
ThreadingHTTPServer(("127.0.0.1", 5598), H).serve_forever()
