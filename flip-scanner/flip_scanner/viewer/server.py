"""
Tiny local dashboard server - no Flask required. Serves the static
index.html page plus a live /hits.json endpoint (re-read from the SQLite
hits store on every request, so you always see the latest scan results).

Run with:
    flip-scanner-viewer
    # or: python -m flip_scanner.viewer.server

Then open http://localhost:8000
"""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from ..storage import HitsStore

STATIC_DIR = Path(__file__).parent / "static"
PORT = 8000


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._serve_file(STATIC_DIR / "index.html", "text/html; charset=utf-8")
        elif self.path == "/hits.json":
            self._serve_hits_json()
        else:
            self.send_response(404)
            self.end_headers()

    def _serve_file(self, path: Path, content_type: str):
        if not path.exists():
            self.send_response(404)
            self.end_headers()
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.end_headers()
        self.wfile.write(body)

    def _serve_hits_json(self):
        hits = HitsStore().all_hits()
        body = json.dumps(hits, indent=2, default=str).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass  # keep the console quiet


def main():
    server = HTTPServer(("localhost", PORT), DashboardHandler)
    print(f"flip-scanner dashboard running at http://localhost:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
