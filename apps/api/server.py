"""Read-only JSON API for a local generated atlas release."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

try:
    from apps.api.query import dispatch
    from apps.api import repository
except ModuleNotFoundError:
    from query import dispatch
    import repository

ROOT = Path(__file__).resolve().parents[2]
RELEASE = Path(os.environ.get("ATLAS_RELEASE_PATH", ROOT / "datasets" / "fixtures" / "atlas.json"))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query, keep_blank_values=True)
        api_path = parsed.path
        selected_release = params.get("release_id", [None])[0]
        segments = api_path.strip("/").split("/")
        if len(segments) >= 5 and segments[:3] == ["api", "v1", "releases"]:
            selected_release = segments[3]
            api_path = "/api/v1/" + "/".join(segments[4:])
        if os.environ.get("ATLAS_DATABASE_URL"):
            try:
                if parsed.path == "/api/v1/releases":
                    self.send_json({"items": repository.list_releases()}, 200, "public, max-age=60")
                    return
                if parsed.path == "/api/v1/datasets":
                    self.send_json({"items": repository.list_releases()}, 200, "public, max-age=60")
                    return
                data = repository.get_release(selected_release)
            except Exception:
                self.send_json({"error": {"code": "database_unavailable", "message": "Release storage is unavailable"}}, 503)
                return
        else:
            try:
                data = json.loads(RELEASE.read_text())
            except (OSError, json.JSONDecodeError):
                self.send_json({"error": {"code": "release_unavailable", "message": "Configured release is unavailable"}}, 503)
                return
        if data is None:
            self.send_json({"error": {"code": "not_found", "message": "Release not found"}}, 404)
            return
        body, status = dispatch(api_path, params, data)
        cache = f"public, max-age=31536000, immutable" if selected_release else "no-store"
        self.send_json(body, status, cache)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path not in ("/api/v1/compare", "/api/v1/export"):
            self.send_json({"error": {"code": "not_found", "message": "No endpoint at this path"}}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 65536:
                raise ValueError
            request = json.loads(self.rfile.read(length))
            if not isinstance(request, dict):
                raise ValueError
        except (ValueError, json.JSONDecodeError):
            self.send_json({"error": {"code": "invalid_request", "message": "Request body must be a JSON object up to 64 KiB"}}, 400)
            return
        for key in ("base_release_id", "target_release_id"):
            if key in request and (not isinstance(request[key], str) or not request[key] or len(request[key]) > 200):
                self.send_json({"error": {"code": "invalid_parameter", "message": f"{key} must be a non-empty release ID of at most 200 characters"}}, 400)
                return
        if parsed.path.endswith("compare") and ("base_release_id" not in request or "target_release_id" not in request):
            self.send_json({"error": {"code": "invalid_request", "message": "Both base_release_id and target_release_id are required"}}, 400)
            return
        if parsed.path.endswith("export") and ("base_release_id" not in request or "collection" not in request):
            self.send_json({"error": {"code": "invalid_request", "message": "base_release_id and collection are required"}}, 400)
            return
        if not os.environ.get("ATLAS_DATABASE_URL"):
            self.send_json({"error": {"code": "database_required", "message": "This operation requires PostgreSQL-backed releases"}}, 503)
            return
        try:
            left = repository.get_release(request.get("base_release_id"))
            right = repository.get_release(request.get("target_release_id")) if parsed.path.endswith("compare") else None
        except Exception:
            self.send_json({"error": {"code": "database_unavailable", "message": "Release storage is unavailable"}}, 503)
            return
        if not left or (parsed.path.endswith("compare") and not right):
            self.send_json({"error": {"code": "not_found", "message": "Requested release not found"}}, 404)
            return
        if parsed.path.endswith("compare"):
            left_topics = {item.get("id"): item for item in left.get("topics", [])}
            right_topics = {item.get("id"): item for item in right.get("topics", [])}
            rows = []
            for topic_id in sorted(left_topics.keys() | right_topics.keys()):
                before = left_topics.get(topic_id, {}).get("papers", 0)
                after = right_topics.get(topic_id, {}).get("papers", 0)
                rows.append({"topic_id": topic_id, "base_papers": before, "target_papers": after, "delta_papers": after - before})
            self.send_json({"base_release_id": left.get("release_id"), "target_release_id": right.get("release_id"), "metric": "papers", "unit": "works", "items": rows[:5000]}, 200)
            return
        collection = request.get("collection")
        if collection not in ("topics", "works", "concepts"):
            self.send_json({"error": {"code": "invalid_parameter", "message": "collection must be topics, works, or concepts"}}, 400)
            return
        items = left.get(collection, [])
        if len(items) > 5000:
            self.send_json({"error": {"code": "export_too_large", "message": "Exports are limited to 5,000 records"}}, 413)
            return
        self.send_json({"release_id": left.get("release_id"), "collection": collection, "items": items}, 200)

    def send_json(self, value, status=200, cache_control="no-store"):
        body = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache_control)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        print("api: " + fmt % args)


if __name__ == "__main__":
    port = int(os.environ.get("ATLAS_API_PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Research Frontier Atlas API listening on http://127.0.0.1:{port} using {RELEASE}")
    server.serve_forever()
