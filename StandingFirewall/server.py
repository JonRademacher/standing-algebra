"""Standard-library HTTP server for the Standing Firewall console.

Run it from the repository root::

    python3 -m StandingFirewall.server --host 0.0.0.0 --port 3000

It serves the single-page console from ``StandingFirewall/static`` and a small
JSON API over ``StandingFirewall.engine``. There are no third-party
dependencies.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import archive, comparator, engine

STATIC = Path(__file__).resolve().parent / "static"
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
    ".ico": "image/x-icon",
}
MAX_BODY = 1_000_000


class Handler(BaseHTTPRequestHandler):
    server_version = "standing-firewall/1.0"
    protocol_version = "HTTP/1.1"

    # -- plumbing -------------------------------------------------------

    def _send(self, status: int, body: bytes, content_type: str,
              cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, payload: object, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json({"error": message}, status)

    def _body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("invalid Content-Length") from None
        if length <= 0:
            return {}
        if length > MAX_BODY:
            raise ValueError("request body too large")
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError(f"body is not valid JSON: {error}") from None
        if not isinstance(payload, dict):
            raise ValueError("body must be a JSON object")
        return payload

    def _static(self, path: str) -> None:
        name = path[len("/static/"):]
        if not name or "/" in name or "\\" in name or name.startswith("."):
            self._error(404, "not found")
            return
        target = (STATIC / name).resolve()
        if STATIC.resolve() not in target.parents or not target.is_file():
            self._error(404, "not found")
            return
        content_type = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self._send(200, target.read_bytes(), content_type)

    # -- routing --------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802 (http.server API)
        parsed = urlparse(self.path)
        path, query = parsed.path, parse_qs(parsed.query)
        try:
            if path in ("/", "/index.html"):
                self._static("/static/index.html")
            elif path.startswith("/static/"):
                self._static(path)
            elif path in ("/favicon.svg", "/favicon.ico"):
                self._static("/static/favicon.svg")
            elif path == "/api/health":
                self._json(
                    {
                        "ok": True,
                        "service": "standing-firewall",
                        "engine": "standing_policy",
                        "scenarios": [scenario["id"] for scenario in engine.SCENARIOS],
                    }
                )
            elif path == "/api/scenarios":
                self._json(
                    {
                        "scenarios": [
                            engine.public_scenario(scenario) for scenario in engine.SCENARIOS
                        ]
                    }
                )
            elif path == "/api/receipts":
                run_id = query.get("run", [""])[0]
                if not run_id:
                    self._error(400, "missing run id")
                    return
                self._json(engine.receipt_entries(run_id))
            elif path == "/api/comparator":
                scenario = query.get("scenario", ["growth"])[0]
                self._json(comparator.compare(scenario))
            elif path == "/api/archive":
                self._json(archive.summary())
            elif path == "/api/archive/file":
                try:
                    node_id = int(query.get("id", [""])[0])
                except ValueError:
                    self._error(400, "id must be an integer")
                    return
                self._json(archive.content(node_id))
            elif path == "/api/formal":
                refresh = query.get("refresh", ["0"])[0] in ("1", "true", "yes")
                self._json(engine.formal_checks(refresh=refresh))
            else:
                self._error(404, "not found")
        except ValueError as error:
            self._error(400, str(error))
        except Exception as error:  # noqa: BLE001 - report, do not crash the server
            self._error(500, f"{type(error).__name__}: {error}")

    def do_POST(self) -> None:  # noqa: N802 (http.server API)
        path = urlparse(self.path).path
        try:
            body = self._body()
            if path == "/api/simulate":
                scenario = str(body.get("scenario", "growth"))
                steps = int(body.get("steps", 20))
                repair = str(body.get("repair", "escalate"))
                self._json(engine.simulate(scenario, steps=steps, repair=repair))
            elif path == "/api/attacks":
                scenario = str(body.get("scenario", "growth"))
                self._json(engine.run_attacks(scenario))
            elif path == "/api/screen":
                scenario = str(body.get("scenario", "growth"))
                observation = body.get("observation") or {}
                if not isinstance(observation, dict):
                    raise ValueError("observation must be an object")
                context = str(body.get("context", "healthy"))
                output = body.get("output") or {}
                if not isinstance(output, dict):
                    raise ValueError("output must be an object")
                repair = str(body.get("repair", "escalate"))
                self._json(
                    engine.screen(scenario, observation, output,
                                  context=context, repair=repair)
                )
            elif path == "/api/receipts/tamper":
                run_id = str(body.get("run", ""))
                if not run_id:
                    raise ValueError("missing run id")
                self._json(engine.tamper_and_verify(run_id))
            else:
                self._error(404, "not found")
        except (TypeError, ValueError) as error:
            self._error(400, str(error))
        except Exception as error:  # noqa: BLE001
            self._error(500, f"{type(error).__name__}: {error}")

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def log_message(self, fmt: str, *args: object) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def make_server(host: str = "0.0.0.0", port: int = 3000) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="StandingFirewall.server")
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "3000")))
    args = parser.parse_args(argv)

    if not (STATIC / "index.html").is_file():
        sys.exit(f"console assets not found at {STATIC}")
    server = make_server(args.host, args.port)
    print(
        f"Standing Firewall serving on http://{args.host}:{args.port} "
        f"(engine: standing_policy)",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
