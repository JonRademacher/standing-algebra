"""Small standard-library HTTP app for Boundary Ledger."""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .engine import AnalysisError, analyze

STATIC = Path(__file__).with_name("static")
MAX_BODY = 1_000_000


class Handler(BaseHTTPRequestHandler):
    server_version = "BoundaryLedger/1"

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/health":
            data = json.dumps({"ok": True, "product": "Boundary Ledger", "version": 1}).encode()
            self._send(200, data, "application/json; charset=utf-8")
            return
        names = {"/": "index.html", "/app.js": "app.js", "/styles.css": "styles.css"}
        if path not in names:
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        file_path = STATIC / names[path]
        self._send(200, file_path.read_bytes(), "text/html; charset=utf-8" if path == "/" else ("text/javascript; charset=utf-8" if path.endswith(".js") else "text/css; charset=utf-8"))

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/analyze":
            self._send(404, b'{"error":"not found"}', "application/json; charset=utf-8")
            return
        try:
            length = int(self.headers.get("Content-Length", "-1"))
            if length < 0 or length > MAX_BODY:
                raise AnalysisError(f"request body must be between 0 and {MAX_BODY} bytes")
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise AnalysisError("incomplete request body")
            workflow = json.loads(raw.decode("utf-8"))
            result = analyze(workflow)
            body = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self._send(200, body, "application/json; charset=utf-8")
        except (UnicodeDecodeError, json.JSONDecodeError, AnalysisError, ValueError) as error:
            body = json.dumps({"error": str(error)}, ensure_ascii=False).encode("utf-8")
            self._send(400, body, "application/json; charset=utf-8")

    def log_message(self, fmt: str, *args: object) -> None:
        # Avoid writing submitted workflow data to server logs.
        super().log_message(fmt, *args)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the local Boundary Ledger web application")
    parser.add_argument("--host", default="127.0.0.1", help="bind address (default: loopback only)")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Boundary Ledger running at http://{args.host}:{args.port} (local-only by default)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
