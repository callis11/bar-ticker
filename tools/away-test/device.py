"""A pretend "other device" that sits at the ticker's address on somebody else's Wi-Fi (a printer, a TV, a camera).
Used to check that the karaoke PC doesn't mistake it for the ticker (barkaoke.py: is_ticker / ticker_answers).

  python device.py <address> <port> <mode-file>

The mode is read from <mode-file> on every request, so a test can switch it without restarting:
  page      200 with a web page (most printers / TVs)
  json      200 with some other JSON
  missing   404 for everything
  https     302 to https://<address>/ (devices that only speak https)
  login     401
  broken    500
  silent    takes the connection and never answers
"""
import sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ADDR, PORT, MODE = sys.argv[1], int(sys.argv[2]), sys.argv[3]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        mode = open(MODE).read().strip()
        if mode == "silent":
            time.sleep(30)
            return
        code, body, ctype, extra = {
            "page": (200, b"<html><title>HP LaserJet</title><body>Printer status: ready</body></html>", "text/html", {}),
            "json": (200, b'{"name": "Living Room TV", "model": "X"}', "application/json", {}),
            "missing": (404, b"not found", "text/plain", {}),
            "https": (302, b"", "text/plain", {"Location": f"https://{ADDR}/"}),
            "login": (401, b"sign in", "text/plain", {"WWW-Authenticate": "Basic"}),
            "broken": (500, b"oops", "text/plain", {}),
        }[mode]
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in extra.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)


ThreadingHTTPServer((ADDR, PORT), H).serve_forever()
