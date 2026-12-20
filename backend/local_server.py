"""Local HTTP development server wrapping the AWS Lambda handler."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlparse

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from handler import lambda_handler  # noqa: E402


class LocalLambdaHttpHandler(BaseHTTPRequestHandler):
    """Translate local HTTP GET/POST requests into API Gateway HTTP API v2 Lambda events."""

    def do_OPTIONS(self) -> None:
        self._dispatch("OPTIONS")

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        raw_qs = parse_qs(parsed.query, keep_blank_values=True)
        query_params = {k: v[-1] for k, v in raw_qs.items() if v}

        content_len = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(content_len).decode("utf-8") if content_len > 0 else ""

        if parsed.path == "/prewarm" and method == "GET":
            result = lambda_handler({"action": "prewarm"})
            body = json.dumps(result).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        event = {
            "rawPath": parsed.path,
            "queryStringParameters": query_params,
            "body": raw_body,
            "requestContext": {"http": {"method": method}},
        }
        response = lambda_handler(event)
        status = int(response.get("statusCode", 200))
        headers = response.get("headers") or {}
        body = (response.get("body") or "").encode("utf-8")

        self.send_response(status)
        for key, val in headers.items():
            self.send_header(key, val)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body and method != "OPTIONS":
            self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), LocalLambdaHttpHandler)
    print(f"Winter Window local API listening on http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down local API server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
