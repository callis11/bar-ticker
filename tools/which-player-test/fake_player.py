#!/usr/bin/env python3
"""A pretend karaoke PC for the "which player is it" test.
   python3 fake_player.py PORT KIND INFO_DELAY
KIND ours = answers like Bar Karaoke (barkaoke.py's own /now_playing and /get_queue shapes, copied from it);
     plain = answers like a plain PiKaraoke (no /api/info page: 404).
INFO_DELAY = seconds /api/info takes to answer (a busy PC)."""
import json, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
PORT, KIND, DELAY = int(sys.argv[1]), sys.argv[2], float(sys.argv[3])
PLAYING = len(sys.argv) > 4 and sys.argv[4] == "playing"
HITS = {"info": 0}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers()
        try: self.wfile.write(b)
        except Exception: pass
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0); self.rfile.read(n); self.reply(200, {"ok": True})
    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/now_playing":
            if KIND == "ours":
                if PLAYING:
                    return self.reply(200, {"now_playing": "Zach Bryan - Nine Ball", "now_playing_user": "Andrew", "now_playing_url": "q1:abc", "now_playing_duration": 191,
                                            "now_playing_position": 12.0, "is_paused": False, "kind": "video", "alt_ready": False, "switching": False, "file": "", "id": "q1", "open_mic": False})
                return self.reply(200, {"now_playing": None, "now_playing_user": None, "now_playing_position": None, "is_paused": False, "holding_file": "", "up_next": "Fall Out Boy - Dance, Dance", "next_user": "Allie Callie"})
            return self.reply(200, {"now_playing": None, "now_playing_user": None, "now_playing_position": None, "is_paused": False, "up_next": None, "next_user": None, "volume": 0.85})
        if p == "/get_queue":
            if KIND == "ours":
                return self.reply(200, [{"title": "Fall Out Boy - Dance, Dance", "user": "Allie Callie", "file": "", "id": "q2", "kind": "video", "status": "getting", "progress": 78, "song": "dance dance", "dur": 180, "ready_in": 20, "words_in": 60, "starts_in": 90},
                                        {"title": "Matchbox Twenty - 3AM", "user": "Tristan", "file": "x.mp4", "id": "q3", "kind": "video", "status": "ready", "progress": 100, "song": "3am", "dur": 226, "ready_in": 0, "words_in": 0, "starts_in": 270}])
            return self.reply(200, [])
        if p == "/api/info":
            HITS["info"] += 1
            if KIND != "ours":
                return self.reply(404, {"error": "not found"})
            time.sleep(DELAY)
            return self.reply(200, {"app": "barkaoke", "ver": 1, "version": "184"})
        if p == "/api/standin":
            return self.reply(200, {"ticker_up": False})
        if p == "/hits":
            return self.reply(200, HITS)
        return self.reply(200 if KIND == "ours" else 404, {})
ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
