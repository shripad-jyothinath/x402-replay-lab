"""A tiny HTTP server that speaks the 402 handshake."""

from __future__ import annotations

import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .challenge import PaymentEnvelope
from .gate import PaymentGate
from .money import to_units

PRICES = {
    "/api/cheap": to_units("0.01"),
    "/api/expensive": to_units("5"),
}


class LabServer:
    """Runs in a background thread. Port 0 asks the OS for a free port."""

    def __init__(self, gate: PaymentGate, host: str = "127.0.0.1", port: int = 0):
        self.gate = gate
        self._httpd = ThreadingHTTPServer((host, port), self._make_handler())
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        host, port = self._httpd.server_address[:2]
        return f"http://{host}:{port}"

    def start(self) -> "LabServer":
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        if self._thread:
            self._thread.join(timeout=2)

    def __enter__(self) -> "LabServer":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()

    def _make_handler(self):
        gate = self.gate

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:  # keep the demo output clean
                pass

            def do_GET(self) -> None:
                path = urlparse(self.path).path

                if path == "/health":
                    return self._send(200, {"ok": True})

                if path not in PRICES:
                    return self._send(404, {"error": "not_found"})

                header = self.headers.get("X-PAYMENT")
                if not header:
                    challenge = gate.quote(path, PRICES[path])
                    return self._send(
                        402,
                        {
                            "error": "payment_required",
                            "accepts": [challenge.to_dict()],
                        },
                    )

                try:
                    raw = json.loads(base64.b64decode(header))
                    envelope = PaymentEnvelope(
                        payload=raw["payload"], signature=raw["signature"]
                    )
                except Exception:
                    return self._send(400, {"error": "payment_malformed"})

                result = gate.settle(
                    envelope,
                    path,
                    idempotency_key=self.headers.get("Idempotency-Key"),
                )
                body = result.to_body()
                body["resource"] = path
                return self._send(result.status, body)

            def _send(self, status: int, body: dict) -> None:
                encoded = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

        return Handler
