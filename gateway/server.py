"""Secure Runtime Gateway HTTP, loopback saja, autentikasi token lokal.

Token diambil dari environment ``AAZ_GATEWAY_TOKEN`` (atau argumen eksplisit
untuk test) dan dibandingkan konstan-waktu. Tanpa token server menolak
start (fail-closed). ``owner_id`` dari JSON tidak pernah dipercaya.
Hanya ``GET /v1/health`` yang terbuka, dengan payload minimal.
"""

from __future__ import annotations

import hmac
import json
import os
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from gateway.service import AazCoreService, ServiceError
from security.redaction import redact_value

MAX_PAYLOAD = 65_536
# Hasil snapshot UI dari APK boleh lebih besar, tetap terbatas.
MAX_DEVICE_RESULT_PAYLOAD = 1_048_576


class GatewayServer:
    def __init__(self, service: AazCoreService, *, token: str | None = None,
                 host: str = "127.0.0.1", port: int = 3002) -> None:
        if host not in {"127.0.0.1", "localhost"}:
            raise ValueError("Gateway hanya boleh bind ke loopback.")
        self.token = token if token is not None else os.environ.get("AAZ_GATEWAY_TOKEN", "")
        if not self.token or len(self.token) < 16:
            raise ValueError("AAZ_GATEWAY_TOKEN wajib disetel (minimal 16 karakter); gateway menolak start tanpa token.")
        self.service = service
        self.host, self.port = host, port
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def _authorized(self, header: str | None) -> bool:
        if not header or not header.startswith("Bearer "):
            return False
        return hmac.compare_digest(header[len("Bearer "):], self.token)

    def handle(self, method: str, raw_path: str, body: dict[str, Any] | None,
               auth_header: str | None) -> tuple[int, dict[str, Any]]:
        parsed = urlparse(raw_path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)
        if method == "GET" and path == "/v1/health":
            return 200, {"ok": True, "service": "aaz-gateway", "version": "v1"}
        if not self._authorized(auth_header):
            return 401, {"ok": False, "error": "Autentikasi token lokal diperlukan."}
        body = body or {}
        try:
            if method == "GET" and path == "/v1/status":
                return 200, self.service.status(probe=query.get("probe") == ["1"])
            if method == "GET" and path == "/v1/departments":
                return 200, {"ok": True, "departments": self.service.departments()}
            if method == "GET" and path == "/v1/workers":
                return 200, {"ok": True, "workers": self.service.workers()}
            if method == "POST" and path == "/v1/tasks":
                return 201, {"ok": True, "task": self.service.submit_task(body)}
            if method == "GET" and path.startswith("/v1/tasks/"):
                return 200, {"ok": True, "task": self.service.get_task(path.rsplit("/", 1)[1])}
            if method == "POST" and path == "/v1/approvals":
                return 201, {"ok": True, "approval": self.service.create_approval(body)}
            if method == "GET" and path == "/v1/approvals":
                status = (query.get("status") or [None])[0]
                return 200, {"ok": True, "approvals": self.service.store.list_approvals(status)}
            if method == "POST" and path.startswith("/v1/approvals/") and path.endswith("/decision"):
                approval_id = path.split("/")[3]
                return 200, {"ok": True, **self.service.decide_approval(approval_id, body)}
            if method == "GET" and path == "/v1/audit":
                limit = int((query.get("limit") or ["100"])[0])
                return 200, {"ok": True, "audit": self.service.store.list_audit(limit)}
            if method == "GET" and path == "/v1/audit/verify":
                return 200, {"ok": True, "verification": self.service.store.verify_audit()}
            # --- device control (APK AccessibilityService, loopback) ---
            if method == "GET" and path == "/v1/device/status":
                return 200, self.service.device_status()
            if method == "POST" and path == "/v1/device/register":
                return 200, self.service.register_device(body)
            if method == "POST" and path == "/v1/device/trusted-session":
                return 200, self.service.set_trusted_session(body)
            if method == "POST" and path == "/v1/device/actions":
                return 201, self.service.submit_device_action(body)
            if method == "GET" and path == "/v1/device/actions":
                limit = int((query.get("limit") or ["50"])[0])
                return 200, self.service.list_device_actions(limit)
            if method == "GET" and path == "/v1/device/actions/next":
                return 200, self.service.claim_device_action()
            if method == "POST" and path.startswith("/v1/device/actions/") \
                    and path.endswith("/result"):
                return 200, self.service.report_device_result(path.split("/")[4], body)
            if method == "GET" and path.startswith("/v1/device/actions/"):
                return 200, self.service.get_device_action(path.rsplit("/", 1)[1])
            # --- general agent loop (Manus/OpenManus-style, bounded) ---
            if method == "POST" and path == "/v1/agent/runs":
                return 201, self.service.start_agent_run(body)
            if method == "GET" and path.startswith("/v1/agent/runs/"):
                return 200, self.service.get_agent_run(path.rsplit("/", 1)[1])
            if method == "POST" and path.startswith("/v1/agent/runs/") \
                    and path.endswith("/step"):
                return 200, self.service.step_agent_run(path.split("/")[4], body)
            if method == "POST" and path.startswith("/v1/agent/runs/") \
                    and path.endswith("/stop"):
                return 200, self.service.stop_agent_run(path.split("/")[4])
        except ServiceError as exc:
            return exc.status, {"ok": False, "error": str(exc)}
        except (ValueError, TypeError) as exc:
            return 400, {"ok": False, "error": str(exc)}
        return 404, {"ok": False, "error": "Endpoint tidak ditemukan."}

    def start_background(self) -> int:
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send(self, code: int, payload: dict[str, Any]) -> None:
                raw = json.dumps(redact_value(payload, max_string=4000),
                                 ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:  # noqa: N802
                code, payload = parent.handle("GET", self.path, None,
                                              self.headers.get("Authorization"))
                self._send(code, payload)

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0") or "0")
                limit = MAX_DEVICE_RESULT_PAYLOAD if self.path.startswith(
                    "/v1/device/actions/") and self.path.endswith("/result") else MAX_PAYLOAD
                if length > limit:
                    self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                               {"ok": False, "error": "Payload terlalu besar."})
                    return
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8")) if raw else {}
                    if not isinstance(data, dict):
                        raise ValueError("Body harus objek JSON.")
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
                    self._send(HTTPStatus.BAD_REQUEST,
                               {"ok": False, "error": "JSON tidak valid."})
                    return
                code, payload = parent.handle("POST", self.path, data,
                                              self.headers.get("Authorization"))
                self._send(code, payload)

        self._httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return int(self._httpd.server_address[1])

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
