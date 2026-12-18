"""Lightweight local HTTP server wrapping api_handler.py for free local dev & demos."""

from __future__ import annotations

import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from backend.api_handler import lambda_handler
from backend.db import FrostWatchDB


class _LocalApiHandler(BaseHTTPRequestHandler):
    db: FrostWatchDB

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(parsed.query).items() if v}
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(length).decode("utf-8") if length > 0 else ""

        resp = lambda_handler(
            {
                "httpMethod": method,
                "path": parsed.path,
                "queryStringParameters": query,
                "body": body,
            },
            db=self.db,
        )
        self.send_response(resp["statusCode"])
        for k, v in resp.get("headers", {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(resp["body"].encode("utf-8"))

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_OPTIONS(self) -> None:
        self._dispatch("OPTIONS")


def run_server(port: int = 8000) -> None:
    db = FrostWatchDB()
    db.ensure_tables()
    _LocalApiHandler.db = db
    server = HTTPServer(("0.0.0.0", port), _LocalApiHandler)
    print(f"FrostWatch local API listening on http://localhost:{port}")
    server.serve_forever()


if __name__ == "__main__":
    run_server(int(os.getenv("PORT", "8000")))
