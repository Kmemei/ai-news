#!/usr/bin/env python3
"""Serve the AI 前沿雷达 page on Altare (or any host that sets PORT).

Static for now: serves docs/index.html at /, the raw data at
/data/ai_news.json, and /health for the platform health check.
Stdlib only, no dependencies.
"""
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ROUTES = {
    "/": (ROOT / "docs" / "index.html", "text/html; charset=utf-8"),
    "/index.html": (ROOT / "docs" / "index.html", "text/html; charset=utf-8"),
    "/data/ai_news.json": (ROOT / "data" / "ai_news.json", "application/json; charset=utf-8"),
}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/health":
            body = b"ok"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        route = ROUTES.get(path)
        if route is None or not route[0].is_file():
            self.send_error(404)
            return
        body = route[0].read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", route[1])
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
