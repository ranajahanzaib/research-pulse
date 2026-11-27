"""Read-only JSON API for a local generated atlas release."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

try:
    from apps.api.query import dispatch
except ModuleNotFoundError:
    from query import dispatch

ROOT = Path(__file__).resolve().parents[2]
RELEASE = Path(os.environ.get("ATLAS_RELEASE_PATH", ROOT / "datasets" / "fixtures" / "atlas.json"))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            data = json.loads(RELEASE.read_text())
        except (OSError, json.JSONDecodeError) as exc:
            self.send_json({"error": {"code": "release_unavailable", "message": str(exc)}}, 503)
            return
        parsed = urlparse(self.path)
        body, status = dispatch(parsed.path, parse_qs(parsed.query), data)
        self.send_json(body, status)

    def send_json(self, value, status=200):
        body = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        print("api: " + fmt % args)


if __name__ == "__main__":
    port = int(os.environ.get("ATLAS_API_PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Research Frontier Atlas API listening on http://127.0.0.1:{port} using {RELEASE}")
    server.serve_forever()
