"""Loopback Control API (127.0.0.1:3002) & Asyncio Auto-Heal Supervisor untuk AAZ v2."""

from __future__ import annotations

import asyncio
import hmac
import json
import os
import threading
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import pathlib
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from security.redaction import redact_value
from self_management.delete_gate import DeleteApprovalError, DeleteApprovalGate
from self_management.health_and_repair import SelfHealMonitor, SelfRepairEngine
from self_management.store import SelfManagementStore


class AazControlServer:
    """Server kontrol lokal khusus loopback (127.0.0.1) untuk sinkronisasi APK v2 <-> SQLite backend."""

    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = 3002,
        repo_root: Path | str | None = None,
        store: SelfManagementStore | None = None,
        repair_engine: SelfRepairEngine | None = None,
        token: str | None = None,
    ) -> None:
        if host not in {"127.0.0.1", "localhost"}:
            raise ValueError("AazControlServer hanya boleh mengikat ke alamat loopback (127.0.0.1).")
        # Fail-closed: token lokal wajib, sama seperti gateway v1.
        # Sumber: argumen eksplisit (test) > env AAZ_GATEWAY_TOKEN >
        # file ~/.aaz-gateway-token milik Owner. Tanpa token: menolak start.
        if token is None:
            token = os.environ.get("AAZ_GATEWAY_TOKEN", "")
        if not token:
            token_file = pathlib.Path.home() / ".aaz-gateway-token"
            if token_file.is_file():
                token = token_file.read_text(encoding="utf-8").strip()
        if not token or len(token) < 16:
            raise ValueError(
                "AAZ_GATEWAY_TOKEN wajib disetel (minimal 16 karakter); "
                "control server v2 menolak start tanpa token.")
        self._token = token
        self.host = host
        self.port = port
        self.repo_root = Path(repo_root or Path(__file__).resolve().parent.parent).resolve()
        self.store = store or SelfManagementStore()
        self.monitor = SelfHealMonitor(self.store)
        self.repair_engine = repair_engine or SelfRepairEngine(self.store, self.monitor)
        self.delete_gate = DeleteApprovalGate(self.store, allowed_root=self.repo_root / "workspace")
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def _authorized(self, header: str | None) -> bool:
        if not header or not header.startswith("Bearer "):
            return False
        return hmac.compare_digest(header[len("Bearer "):], self._token)

    def handle_get(self, path: str, auth_header: str | None = None) -> tuple[int, dict[str, Any]]:
        if not self._authorized(auth_header):
            return HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Autentikasi token lokal diperlukan."}
        clean = urlparse(path).path.rstrip("/") or "/"
        if clean == "/v2/health":
            services = [asdict(s) for s in self.store.list_service_health()]
            if not services:
                services = [asdict(s) for s in self.monitor.probe_all()]
            return HTTPStatus.OK, {
                "ok": True,
                "services": [
                    {**s, "status": s["status"].value if hasattr(s["status"], "value") else s["status"]}
                    for s in services
                ],
            }
        if clean == "/v2/departments":
            depts = self.store.list_departments()
            return HTTPStatus.OK, {
                "ok": True,
                "departments": [
                    {
                        "department_id": d.department_id.value,
                        "display_name": d.display_name,
                        "mapped_agents": d.mapped_agents,
                        "status": d.status.value,
                        "current_task": d.current_task,
                        "last_error": d.last_error,
                        "updated_at": d.updated_at,
                    }
                    for d in depts
                ],
            }
        if clean == "/v2/approvals/delete":
            records = self.store.list_delete_approvals()
            return HTTPStatus.OK, {
                "ok": True,
                "approvals": [
                    {
                        "request_id": r.request_id,
                        "target_path": r.target_path,
                        "reason": r.reason,
                        "requested_by": r.requested_by,
                        "status": r.status.value,
                        "created_at": r.created_at,
                        "decided_at": r.decided_at,
                        "executed_at": r.executed_at,
                        "decided_by": r.decided_by,
                    }
                    for r in records
                ],
            }
        if clean == "/v2/audit":
            return HTTPStatus.OK, {
                "ok": True,
                "audit": self.store.list_audit(limit=100),
            }
        return HTTPStatus.NOT_FOUND, {"ok": False, "error": "Endpoint tidak ditemukan."}

    def handle_post(self, path: str, body: dict[str, Any],
                    auth_header: str | None = None) -> tuple[int, dict[str, Any]]:
        if not self._authorized(auth_header):
            return HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Autentikasi token lokal diperlukan."}
        clean = urlparse(path).path.rstrip("/") or "/"
        if clean == "/v2/heal":
            snapshot = self.repair_engine.ensure_primary_healthy_or_heal()
            return HTTPStatus.OK, {
                "ok": True,
                "service": {
                    "service_id": snapshot.service_id,
                    "endpoint": snapshot.endpoint,
                    "status": snapshot.status.value,
                    "latency_ms": snapshot.latency_ms,
                    "auto_heal_count": snapshot.auto_heal_count,
                    "detail": snapshot.detail,
                },
            }
        if clean == "/v2/approvals/delete/propose":
            try:
                rec = self.delete_gate.propose_delete(
                    target_path=str(body.get("target_path", "")),
                    reason=str(body.get("reason", "")),
                    requested_by=str(body.get("requested_by", "apk_v2")),
                )
            except DeleteApprovalError as exc:
                return HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)}
            return HTTPStatus.CREATED, {
                "ok": True,
                "approval": {
                    "request_id": rec.request_id,
                    "target_path": rec.target_path,
                    "reason": rec.reason,
                    "status": rec.status.value,
                },
            }

        parts = [p for p in clean.split("/") if p]
        if len(parts) == 5 and parts[:3] == ["v2", "approvals", "delete"]:
            req_id = parts[3]
            action = parts[4]
            # owner_id dari body tidak pernah dipercaya; token adalah batas auth.
            owner_id = "owner"
            try:
                if action == "approve":
                    rec = self.delete_gate.approve_delete(req_id, owner_id=owner_id)
                elif action == "reject":
                    rec = self.delete_gate.reject_delete(req_id, owner_id=owner_id)
                elif action == "execute":
                    rec = self.delete_gate.execute_approved_delete(req_id)
                else:
                    return HTTPStatus.NOT_FOUND, {"ok": False, "error": "Aksi tidak dikenal."}
            except DeleteApprovalError as exc:
                return HTTPStatus.CONFLICT, {"ok": False, "error": str(exc)}
            return HTTPStatus.OK, {
                "ok": True,
                "request_id": rec.request_id,
                "status": rec.status.value,
                "executed_at": rec.executed_at,
            }

        return HTTPStatus.NOT_FOUND, {"ok": False, "error": "Endpoint tidak ditemukan."}

    def start_background(self) -> int:
        if self._httpd is not None:
            return int(self._httpd.server_address[1])

        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send_json(self, code: int, payload: dict[str, Any]) -> None:
                safe_payload = redact_value(payload, max_string=2000)
                raw = json.dumps(safe_payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:  # noqa: N802
                code, payload = parent.handle_get(self.path, self.headers.get("Authorization"))
                self._send_json(code, payload)

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0") or "0")
                if length > 65_536:
                    self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "Payload terlalu besar."})
                    return
                raw = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8")) if raw else {}
                    if not isinstance(data, dict):
                        data = {}
                except (UnicodeDecodeError, json.JSONDecodeError):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "JSON tidak valid."})
                    return
                code, payload = parent.handle_post(self.path, data, self.headers.get("Authorization"))
                self._send_json(code, payload)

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


async def autonomous_heal_loop(
    repair_engine: SelfRepairEngine,
    *,
    interval_seconds: float = 15.0,
    stop_event: asyncio.Event | None = None,
) -> None:
    """Loop asyncio otonom yang memeriksa kesehatan layanan dan memulihkan otomatis."""
    while stop_event is None or not stop_event.is_set():
        repair_engine.ensure_primary_healthy_or_heal()
        if stop_event is None:
            await asyncio.sleep(interval_seconds)
        else:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
            except asyncio.TimeoutError:
                continue
