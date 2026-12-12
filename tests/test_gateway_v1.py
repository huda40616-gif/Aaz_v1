"""Test Secure Runtime Gateway v1: API, policy, approval, audit, recovery."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from gateway.departments import list_departments, route_department
from gateway.policy import evaluate_action, fingerprint
from gateway.server import GatewayServer
from gateway.service import AazCoreService, ServiceError
from gateway.store import GatewayStore, StoreError

TOKEN = "test-token-0123456789abcdef"


class GatewayFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.store = GatewayStore(root / "gw.db")
        self.service = AazCoreService(self.store, workspace_root=root / "workspace")
        self.server = GatewayServer(self.service, token=TOKEN, port=0)

    def tearDown(self) -> None:
        self.server.stop()
        self.store.close()
        self.tmp.cleanup()

    def call(self, method, path, body=None, token=TOKEN):
        auth = f"Bearer {token}" if token else None
        return self.server.handle(method, path, body, auth)


class TestAuthAndRouting(GatewayFixture):
    def test_health_open_minimal(self):
        code, payload = self.call("GET", "/v1/health", token=None)
        self.assertEqual(code, 200)
        self.assertNotIn("departments", payload)

    def test_auth_required_and_owner_id_not_trusted(self):
        code, _ = self.call("GET", "/v1/status", token=None)
        self.assertEqual(code, 401)
        code, _ = self.call("POST", "/v1/approvals/x/decision",
                            {"decision": "approve", "owner_id": "owner"}, token="salah-token-0123456789")
        self.assertEqual(code, 401)

    def test_server_refuses_without_token(self):
        with self.assertRaises(ValueError):
            GatewayServer(self.service, token="", port=0)
        with self.assertRaises(ValueError):
            GatewayServer(self.service, token=TOKEN, host="0.0.0.0", port=0)

    def test_six_departments_and_routing(self):
        self.assertEqual(len(list_departments()), 6)
        self.assertEqual(route_department("perbaiki bug aplikasi python"), "development")
        self.assertEqual(route_department("analisis biaya bisnis"), "business")
        self.assertEqual(route_department("halo"), "planning")
        with self.assertRaises(ValueError):
            route_department("x", explicit="tidak-ada")

    def test_read_task_end_to_end(self):
        code, payload = self.call("POST", "/v1/tasks",
                                  {"goal": "riset tren dan analisis dokumen"})
        self.assertEqual(code, 201)
        task = payload["task"]
        self.assertEqual(task["status"], "COMPLETED")
        self.assertEqual(task["department"], "research")
        self.assertTrue(task["plan"])
        code, payload = self.call("GET", f"/v1/tasks/{task['id']}")
        self.assertEqual(payload["task"]["id"], task["id"])
        code, payload = self.call("GET", "/v1/audit/verify")
        self.assertTrue(payload["verification"]["ok"])

    def test_validation(self):
        code, _ = self.call("POST", "/v1/tasks", {"goal": ""})
        self.assertEqual(code, 400)
        code, _ = self.call("GET", "/v1/tidak-ada")
        self.assertEqual(code, 404)


class TestPolicyApproval(GatewayFixture):
    def test_delete_requires_approval_and_never_executes(self):
        target = Path(self.tmp.name) / "workspace" / "penting.txt"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("jangan hapus", encoding="utf-8")
        code, payload = self.call("POST", "/v1/tasks", {
            "goal": "hapus file", "action": {"type": "delete", "path": "penting.txt"}})
        task = payload["task"]
        self.assertEqual(task["status"], "WAITING_APPROVAL")
        self.assertTrue(target.exists())
        approval_id = task["approval"]["id"]
        code, payload = self.call("POST", f"/v1/approvals/{approval_id}/decision",
                                  {"decision": "approve"})
        self.assertEqual(code, 200)
        self.assertFalse(payload["executed"])
        self.assertTrue(target.exists(), "gateway tidak boleh menghapus file")
        self.assertEqual(self.service.get_task(task["id"])["status"], "BLOCKED")

    def test_paid_transaction_blocked_rp0(self):
        policy = evaluate_action({"type": "transaction", "amount_idr": 50000,
                                  "recipient": "contoh"})
        self.assertEqual(policy.decision, "require_approval")
        self.assertFalse(policy.executable_after_approval)
        code, payload = self.call("POST", "/v1/tasks", {
            "goal": "bayar layanan", "action": {"type": "paid_api", "amount_idr": 1000}})
        approval_id = payload["task"]["approval"]["id"]
        code, payload = self.call("POST", f"/v1/approvals/{approval_id}/decision",
                                  {"decision": "approve"})
        self.assertFalse(payload["executed"])

    def test_approval_rejected_cancels(self):
        code, payload = self.call("POST", "/v1/tasks", {
            "goal": "tulis catatan",
            "action": {"type": "write_file", "path": "catatan.txt", "content": "halo"}})
        approval_id = payload["task"]["approval"]["id"]
        code, payload = self.call("POST", f"/v1/approvals/{approval_id}/decision",
                                  {"decision": "reject"})
        self.assertFalse(payload["executed"])
        self.assertFalse((Path(self.tmp.name) / "workspace" / "catatan.txt").exists())

    def test_write_after_approval_create_only_and_reuse_denied(self):
        code, payload = self.call("POST", "/v1/tasks", {
            "goal": "tulis catatan",
            "action": {"type": "write_file", "path": "catatan.txt", "content": "halo"}})
        approval_id = payload["task"]["approval"]["id"]
        code, payload = self.call("POST", f"/v1/approvals/{approval_id}/decision",
                                  {"decision": "approve"})
        self.assertTrue(payload["executed"])
        self.assertTrue(payload["verified"])
        # Reuse: keputusan kedua dan consume kedua harus ditolak.
        code, _ = self.call("POST", f"/v1/approvals/{approval_id}/decision",
                            {"decision": "approve"})
        self.assertEqual(code, 409)
        with self.assertRaises(StoreError):
            self.store.consume_approval(
                approval_id, fingerprint({"type": "write_file", "path": "catatan.txt",
                                          "content": "halo"}))

    def test_expired_approval_denied(self):
        approval = self.store.create_approval(
            task_id=None, action={"type": "delete", "path": "x"},
            fingerprint=fingerprint({"type": "delete", "path": "x"}),
            reason="uji", risk="tinggi", cost_idr=0, ttl_seconds=-1)
        with self.assertRaises(ServiceError):
            self.service.decide_approval(approval["id"], {"decision": "approve"})
        self.assertEqual(self.store.get_approval(approval["id"])["status"], "expired")

    def test_fingerprint_mismatch_denied(self):
        approval = self.store.create_approval(
            task_id=None, action={"type": "write_file", "path": "a.txt", "content": "x"},
            fingerprint="0" * 64, reason="uji", risk="sedang", cost_idr=0)
        self.store.decide_approval(approval["id"], True)
        with self.assertRaises(StoreError):
            self.store.consume_approval(approval["id"], fingerprint(
                {"type": "write_file", "path": "a.txt", "content": "x"}))

    def test_path_escape_denied(self):
        code, payload = self.call("POST", "/v1/tasks", {
            "goal": "tulis di luar",
            "action": {"type": "write_file", "path": "../keluar.txt", "content": "x"}})
        approval_id = payload["task"]["approval"]["id"]
        code, _ = self.call("POST", f"/v1/approvals/{approval_id}/decision",
                            {"decision": "approve"})
        self.assertEqual(code, 403)
        self.assertFalse((Path(self.tmp.name) / "keluar.txt").exists())


class TestAuditRecoveryHttp(GatewayFixture):
    def test_audit_tamper_detected(self):
        self.service.submit_task({"goal": "riset dokumen"})
        self.assertTrue(self.store.verify_audit()["ok"])
        conn = sqlite3.connect(str(Path(self.tmp.name) / "gw.db"))
        conn.execute("UPDATE gw_audit SET event='diubah' WHERE seq=1")
        conn.commit()
        conn.close()
        self.assertFalse(self.store.verify_audit()["ok"])

    def test_recovery_required_after_restart(self):
        task = self.store.create_task("tugas berjalan", "planning", [], None)
        approval = self.store.create_approval(
            task_id=task["id"], action={"type": "delete", "path": "x"},
            fingerprint=fingerprint({"type": "delete", "path": "x"}),
            reason="uji", risk="tinggi", cost_idr=0)
        self.store.decide_approval(approval["id"], True)
        self.store.close()
        reopened = GatewayStore(Path(self.tmp.name) / "gw.db")
        try:
            self.assertEqual(reopened.get_task(task["id"])["status"], "RECOVERY_REQUIRED")
            self.assertEqual(reopened.get_approval(approval["id"])["status"], "expired")
        finally:
            reopened.close()
            self.store = GatewayStore(Path(self.tmp.name) / "gw.db")

    def test_workers_blocked_honestly_and_provider_unavailable(self):
        workers = self.service.workers()
        for w in workers:
            self.assertIn(w["status"], ("READY", "BLOCKED"))
        providers = self.service.providers(probe=True)
        for p in providers:  # di VM ini 3001/8080 tablet tidak terjangkau
            self.assertIn(p["status"], ("UNAVAILABLE", "HEALTHY", "DEGRADED"))

    def test_real_http_roundtrip(self):
        port = self.server.start_background()
        base = f"http://127.0.0.1:{port}"
        with urllib.request.urlopen(base + "/v1/health", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
        req = urllib.request.Request(
            base + "/v1/tasks", method="POST",
            data=json.dumps({"goal": "susun rencana strategi"}).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {TOKEN}"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode())
        self.assertEqual(payload["task"]["status"], "COMPLETED")
        req = urllib.request.Request(base + "/v1/status")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(ctx.exception.code, 401)


if __name__ == "__main__":
    unittest.main()
