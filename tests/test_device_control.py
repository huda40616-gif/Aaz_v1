"""Test kontrol perangkat + loop agen umum (Manus/OpenManus-style)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from gateway.server import GatewayServer
from gateway.service import AazCoreService
from gateway.store import GatewayStore

TOKEN = "test-token-0123456789abcdef"


class DeviceFixture(unittest.TestCase):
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

    def register(self, enabled=True):
        return self.call("POST", "/v1/device/register", {
            "accessibility_enabled": enabled,
            "current_package": "com.example.app",
            "capabilities": ["snapshot", "tap", "type_text"],
            "app_version": "test"})

    def approve(self, approval_id):
        return self.call("POST", f"/v1/approvals/{approval_id}/decision",
                         {"decision": "approve"})


class TestDeviceAuthAndSnapshot(DeviceFixture):
    def test_auth_required(self):
        for method, path, body in [
                ("GET", "/v1/device/status", None),
                ("POST", "/v1/device/actions", {"type": "snapshot"}),
                ("POST", "/v1/device/register", {}),
                ("GET", "/v1/device/actions/next", None),
                ("POST", "/v1/agent/runs", {"goal": "x"})]:
            code, _ = self.call(method, path, body, token=None)
            self.assertEqual(code, 401, path)

    def test_register_and_status(self):
        code, payload = self.register()
        self.assertEqual(code, 200)
        self.assertTrue(payload["device"]["accessibility_enabled"])
        self.assertFalse(payload["device"]["trusted_session"]["active"])
        code, payload = self.call("GET", "/v1/device/status")
        self.assertEqual(payload["device"]["current_package"], "com.example.app")

    def test_snapshot_without_approval_and_result_reported(self):
        self.register()
        code, payload = self.call("POST", "/v1/device/actions", {"type": "snapshot"})
        self.assertEqual(code, 201)
        action = payload["device_action"]
        self.assertEqual(action["status"], "QUEUED")
        self.assertNotIn("approval", payload)
        code, payload = self.call("GET", "/v1/device/actions/next")
        claimed = payload["device_action"]
        self.assertEqual(claimed["id"], action["id"])
        self.assertEqual(claimed["status"], "DISPATCHED")
        # Klaim kedua: antrean kosong, aksi tidak diberikan ulang.
        code, payload = self.call("GET", "/v1/device/actions/next")
        self.assertIsNone(payload["device_action"])
        code, payload = self.call(
            "POST", f"/v1/device/actions/{action['id']}/result",
            {"ok": True, "detail": "ok", "result": {"snapshot": {
                "package": "com.example.app",
                "nodes": [{"ref": "0", "text": "Halo", "clickable": True}]}}})
        self.assertEqual(payload["device_action"]["status"], "COMPLETED")
        # Laporan hasil kedua ditolak.
        code, _ = self.call("POST", f"/v1/device/actions/{action['id']}/result",
                            {"ok": True})
        self.assertEqual(code, 409)
        code, payload = self.call("GET", f"/v1/device/actions/{action['id']}")
        self.assertEqual(
            payload["device_action"]["result"]["result"]["snapshot"]["nodes"][0]["text"],
            "Halo")
        self.assertTrue(self.store.verify_audit()["ok"])


class TestDeviceMutationApproval(DeviceFixture):
    def test_mutation_requires_approval_then_queues(self):
        code, payload = self.call("POST", "/v1/device/actions",
                                  {"type": "tap", "x": 100, "y": 200})
        action = payload["device_action"]
        self.assertEqual(action["status"], "WAITING_APPROVAL")
        # Belum disetujui: tidak bisa diklaim APK.
        code, payload = self.call("GET", "/v1/device/actions/next")
        self.assertIsNone(payload["device_action"])
        code, payload = self.approve(action["approval_id"])
        self.assertEqual(code, 200)
        self.assertTrue(payload["queued"])
        self.assertFalse(payload["executed"])
        code, payload = self.call("GET", "/v1/device/actions/next")
        self.assertEqual(payload["device_action"]["payload"],
                         {"type": "tap", "x": 100, "y": 200})

    def test_approval_reuse_and_rejection(self):
        code, payload = self.call("POST", "/v1/device/actions", {"type": "home"})
        action = payload["device_action"]
        code, _ = self.approve(action["approval_id"])
        self.assertEqual(code, 200)
        code, _ = self.approve(action["approval_id"])  # reuse
        self.assertEqual(code, 409)
        code, payload = self.call("POST", "/v1/device/actions", {"type": "back"})
        rejected = payload["device_action"]
        code, _ = self.call(
            "POST", f"/v1/approvals/{rejected['approval_id']}/decision",
            {"decision": "reject"})
        self.assertEqual(code, 200)
        code, payload = self.call("GET", f"/v1/device/actions/{rejected['id']}")
        self.assertEqual(payload["device_action"]["status"], "REJECTED")

    def test_type_text_redacted_in_api_and_audit(self):
        code, payload = self.call("POST", "/v1/device/actions",
                                  {"type": "type_text", "text": "halo rahasia"})
        action = payload["device_action"]
        self.assertNotIn("halo rahasia", str(payload))
        self.approve(action["approval_id"])
        code, payload = self.call("GET", "/v1/device/actions/next")
        # APK menerima teks utuh untuk diketik; audit tidak.
        self.assertEqual(payload["device_action"]["payload"]["text"], "halo rahasia")
        self.assertNotIn("halo rahasia", str(self.store.list_audit(50)))

    def test_trusted_session_default_off_and_bounded(self):
        code, payload = self.call("POST", "/v1/device/trusted-session",
                                  {"enable": True, "minutes": 10})
        self.assertTrue(payload["device"]["trusted_session"]["active"])
        code, payload = self.call("POST", "/v1/device/actions",
                                  {"type": "open_app", "package": "com.example.app"})
        self.assertEqual(payload["device_action"]["status"], "QUEUED")
        self.assertNotIn("approval", payload)
        code, _ = self.call("POST", "/v1/device/trusted-session",
                            {"enable": True, "minutes": 999})
        self.assertEqual(code, 400)
        self.call("POST", "/v1/device/trusted-session", {"enable": False})
        code, payload = self.call("POST", "/v1/device/actions", {"type": "home"})
        self.assertEqual(payload["device_action"]["status"], "WAITING_APPROVAL")


class TestDeviceForbidden(DeviceFixture):
    def test_forbidden_actions_denied_even_trusted(self):
        self.call("POST", "/v1/device/trusted-session",
                  {"enable": True, "minutes": 10})
        cases = [
            {"type": "type_text", "text": "x", "target_is_password": True},
            {"type": "type_text", "text": "x", "target_hint": "Password"},
            {"type": "type_text", "text": "123456", "target_hint": "Kode OTP"},
            {"type": "tap", "x": 1, "y": 1, "category": "payment"},
            {"type": "tap", "x": 1, "y": 1, "category": "data_deletion"},
            {"type": "open_app", "package": "com.android.settings"},
            {"type": "delete_everything"},
            {"type": "tap", "x": -5, "y": 1},
            {"type": "open_app", "package": "bukan package!"},
        ]
        for body in cases:
            code, _ = self.call("POST", "/v1/device/actions", body)
            self.assertIn(code, (400, 403), body)
        code, payload = self.call("GET", "/v1/device/actions/next")
        self.assertIsNone(payload["device_action"])


class TestAgentLoop(DeviceFixture):
    def test_plan_act_observe_replan_finish(self):
        self.register()
        code, payload = self.call("POST", "/v1/agent/runs", {
            "goal": "buka aplikasi contoh lalu periksa layarnya",
            "max_iterations": 5})
        self.assertEqual(code, 201)
        run = payload["run"]
        self.assertEqual(run["status"], "RUNNING")
        self.assertTrue(run["plan"])
        # Langkah 1: snapshot (baca, tanpa approval).
        code, payload = self.call("POST", f"/v1/agent/runs/{run['id']}/step", {
            "kind": "device", "device_action": {"type": "snapshot"}})
        self.assertEqual(payload["run"]["status"], "WAITING_OBSERVATION")
        # Aksi baru sebelum observasi ditolak.
        code, _ = self.call("POST", f"/v1/agent/runs/{run['id']}/step", {
            "kind": "device", "device_action": {"type": "home"}})
        self.assertEqual(code, 409)
        # APK mengklaim + melaporkan.
        _, claimed = self.call("GET", "/v1/device/actions/next")
        action_id = claimed["device_action"]["id"]
        self.call("POST", f"/v1/device/actions/{action_id}/result",
                  {"ok": True, "result": {"snapshot": {
                      "package": "com.example.app", "nodes": [{"ref": "0"}]}}})
        code, payload = self.call("POST", f"/v1/agent/runs/{run['id']}/step",
                                  {"kind": "observe"})
        self.assertEqual(payload["run"]["status"], "RUNNING")
        self.assertEqual(payload["run"]["iteration"], 1)
        self.assertEqual(payload["next"], "replan")
        # Replan lalu mutasi yang butuh approval.
        code, payload = self.call("POST", f"/v1/agent/runs/{run['id']}/step", {
            "kind": "replan", "plan": ["ketuk tombol", "verifikasi"]})
        self.assertEqual(payload["run"]["iteration"], 2)
        code, payload = self.call("POST", f"/v1/agent/runs/{run['id']}/step", {
            "kind": "device", "device_action": {"type": "tap", "ref": "0.1"}})
        self.assertEqual(payload["run"]["status"], "WAITING_APPROVAL")
        self.approve(payload["approval"]["id"])
        _, claimed = self.call("GET", "/v1/device/actions/next")
        self.call("POST",
                  f"/v1/device/actions/{claimed['device_action']['id']}/result",
                  {"ok": True, "detail": "tapped"})
        code, payload = self.call("POST", f"/v1/agent/runs/{run['id']}/step",
                                  {"kind": "observe"})
        self.assertEqual(payload["run"]["status"], "RUNNING")
        code, payload = self.call("POST", f"/v1/agent/runs/{run['id']}/step", {
            "kind": "finish", "summary": "Tombol diketuk dan terverifikasi."})
        self.assertEqual(payload["run"]["status"], "COMPLETED")
        code, _ = self.call("POST", f"/v1/agent/runs/{run['id']}/step",
                            {"kind": "observe"})
        self.assertEqual(code, 409)
        self.assertTrue(self.store.verify_audit()["ok"])

    def test_iteration_limit_and_safe_stop(self):
        code, payload = self.call("POST", "/v1/agent/runs", {
            "goal": "tugas panjang", "max_iterations": 1})
        run = payload["run"]
        code, payload = self.call("POST", f"/v1/agent/runs/{run['id']}/step", {
            "kind": "replan", "plan": ["langkah lain"]})
        self.assertEqual(payload["run"]["status"], "MAX_ITERATIONS")
        code, payload = self.call("POST", "/v1/agent/runs", {"goal": "tugas lain"})
        run2 = payload["run"]
        code, payload = self.call("POST", f"/v1/agent/runs/{run2['id']}/stop", {})
        self.assertEqual(payload["run"]["status"], "STOPPED")
        code, _ = self.call("POST", "/v1/agent/runs",
                            {"goal": "x", "max_iterations": 999})
        self.assertEqual(code, 400)


if __name__ == "__main__":
    unittest.main()
