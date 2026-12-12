"""A stand-in for the player: what's on and who's in line (state.json), and its YouTube search (search.json)."""
import json, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
R = "/tmp/b96"
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        try:
            st = json.load(open(f"{R}/state.json"))
        except Exception:
            st = {}
        u = urllib.parse.urlsplit(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/api/search":
            ask = (q.get("q") or [""])[0].strip().lower()
            body = {"results": json.load(open(f"{R}/search.json")).get(ask, [])}
            open(f"{R}/player.log", "a").write(f"search: {ask!r} -> {len(body['results'])} results\n")
        else:
            body = {"/now_playing": st.get("now") or {}, "/get_queue": st.get("queue") or [], "/api/info": {"songs_dir": f"{R}/songs"}}.get(u.path, {})
        b = json.dumps(body).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
ThreadingHTTPServer(("127.0.0.1", 5599), H).serve_forever()
