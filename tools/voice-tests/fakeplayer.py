"""A stand-in for the player: says what's on, who's in line and which song it's holding (read from state.json)."""
import json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
S = "/tmp/live/state.json"
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        try:
            st = json.load(open(S))
        except Exception:
            st = {}
        p = self.path.split("?")[0]
        body = {"/now_playing": st.get("now") or {}, "/get_queue": st.get("queue") or [], "/api/info": {"songs_dir": "/tmp/live/songs"}}.get(p, {})
        b = json.dumps(body).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
ThreadingHTTPServer(("127.0.0.1", 5599), H).serve_forever()
