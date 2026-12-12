"""Pengujian menyeluruh untuk paket self_management AAZ v2."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from urllib.request import Request, urlopen

from self_management.backup_manager import BackupManager
from self_management.control_server import AazControlServer
from self_management.delete_gate import DeleteApprovalError, DeleteApprovalGate
from self_management.health_and_repair import ProbeResult, SelfHealMonitor, SelfRepairEngine
from self_management.models import (
    DeleteRequestStatus,
    DepartmentId,
    DepartmentStatus,
    ServiceHealthStatus,
)
from self_management.store import SelfManagementStore
from self_management.working_copy import WorkingCopyPipeline


class SelfManagementV2Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "data" / "agentic_ai_zero.sqlite3"
        self.store = SelfManagementStore(self.db_path)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_six_departments_seeded_and_updatable(self) -> None:
        depts = self.store.list_departments()
        self.assertEqual(len(depts), 6)
        ids = {d.department_id for d in depts}
        self.assertEqual(
            ids,
            {
                DepartmentId.RESEARCH,
                DepartmentId.PLANNING,
                DepartmentId.DEVELOPMENT,
                DepartmentId.OPERATIONS,
                DepartmentId.BUSINESS,
                DepartmentId.QUALITY,
            },
        )
        updated = self.store.update_department(
            DepartmentId.OPERATIONS,
            DepartmentStatus.HEALING,
            current_task="Memulihkan port 3001 dengan Bearer sk-supersecret1234567890abcd",
        )
        self.assertEqual(updated.status, DepartmentStatus.HEALING)
        self.assertNotIn("sk-supersecret", updated.current_task)
        self.assertIn("[REDACTED]", updated.current_task)

    def test_delete_approval_gate_blocks_automatic_deletion_and_requires_owner_approval(self) -> None:
        victim = self.workspace / "penting.txt"
        victim.write_text("data penting", encoding="utf-8")

        gate = DeleteApprovalGate(self.store, allowed_root=self.workspace)
        proposal = gate.propose_delete(str(victim), "Bersihkan berkas uji")
        self.assertEqual(proposal.status, DeleteRequestStatus.PENDING_OWNER_APPROVAL)
        self.assertTrue(victim.exists())

        with self.assertRaises(DeleteApprovalError):
            gate.execute_approved_delete(proposal.request_id)
        self.assertTrue(victim.exists())

        rejected = gate.reject_delete(proposal.request_id)
        self.assertEqual(rejected.status, DeleteRequestStatus.REJECTED)
        self.assertTrue(victim.exists())

        proposal2 = gate.propose_delete(str(victim), "Disetujui secara eksplisit")
        approved = gate.approve_delete(proposal2.request_id, owner_id="owner")
        self.assertEqual(approved.status, DeleteRequestStatus.APPROVED)

        executed = gate.execute_approved_delete(proposal2.request_id)
        self.assertEqual(executed.status, DeleteRequestStatus.EXECUTED)
        self.assertFalse(victim.exists())

    def test_working_copy_isolated_edit_and_auto_rollback_on_failure(self) -> None:
        target = self.workspace / "module_ok.py"
        target.write_text("VALUE = 1\n", encoding="utf-8")

        backup_mgr = BackupManager(self.root / "backups")
        gate = DeleteApprovalGate(self.store, allowed_root=self.workspace)
        pipeline = WorkingCopyPipeline(self.workspace, self.store, backup_mgr, gate)

        # Case 1: invalid Python syntax triggers automatic rollback, original file untouched
        fail_res = pipeline.apply_safe_edit(
            "module_ok.py",
            lambda _: "def broken(:\n",
        )
        self.assertFalse(fail_res.test_passed)
        self.assertFalse(fail_res.committed)
        self.assertTrue(fail_res.rolled_back)
        self.assertEqual(target.read_text(encoding="utf-8"), "VALUE = 1\n")

        # Case 2: valid edit passes verification and commits cleanly
        ok_res = pipeline.apply_safe_edit(
            "module_ok.py",
            lambda old: old.replace("1", "2"),
            verifier=lambda wc: "VALUE = 2" in wc.read_text(encoding="utf-8"),
        )
        self.assertTrue(ok_res.test_passed)
        self.assertTrue(ok_res.committed)
        self.assertFalse(ok_res.rolled_back)
        self.assertEqual(target.read_text(encoding="utf-8"), "VALUE = 2\n")

    def test_self_heal_detects_down_service_and_recovers_automatically(self) -> None:
        state = {"up": False}

        def fake_probe(url: str, _timeout: float) -> ProbeResult:
            if "3001" in url and state["up"]:
                return ProbeResult(healthy=True, status_code=200, latency_ms=12, detail="HTTP 200 OK")
            return ProbeResult(healthy=False, status_code=0, latency_ms=5, detail="Connection refused")

        def fake_restart() -> bool:
            state["up"] = True
            return True

        monitor = SelfHealMonitor(self.store, probe_fn=fake_probe)
        repair = SelfRepairEngine(self.store, monitor, restart_freellmapi_fn=fake_restart)

        snapshot = repair.ensure_primary_healthy_or_heal()
        self.assertEqual(snapshot.status, ServiceHealthStatus.HEALTHY)
        self.assertEqual(snapshot.auto_heal_count, 1)

        ops = next(d for d in self.store.list_departments() if d.department_id == DepartmentId.OPERATIONS)
        self.assertEqual(ops.status, DepartmentStatus.ACTIVE)

    def test_control_server_loopback_endpoints_and_redaction(self) -> None:
        secret_sample = self.workspace / "temp_delete.txt"
        secret_sample.write_text("hapus jika disetujui", encoding="utf-8")

        self.store.append_audit(
            component="AuditTest",
            action="probe",
            outcome="OK",
            details="Authorization: Bearer sk-verysecretkeyvalue12345678",
        )

        def fake_probe(url: str, _timeout: float) -> ProbeResult:
            return ProbeResult(healthy=("3001" in url), status_code=200 if "3001" in url else 0, latency_ms=8, detail="mock")

        monitor = SelfHealMonitor(self.store, probe_fn=fake_probe)
        repair = SelfRepairEngine(self.store, monitor)
        server = AazControlServer(
            host="127.0.0.1",
            port=0,
            token="test-token-control-server-1234",
            repo_root=self.root,
            store=self.store,
            repair_engine=repair,
        )
        port = server.start_background()
        try:
            req_dept = Request(f"http://127.0.0.1:{port}/v2/departments", headers={"Authorization": "Bearer test-token-control-server-1234"})
            with urlopen(req_dept, timeout=3.0) as resp:
                dept_json = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(dept_json["ok"])
                self.assertEqual(len(dept_json["departments"]), 6)

            req_audit = Request(f"http://127.0.0.1:{port}/v2/audit", headers={"Authorization": "Bearer test-token-control-server-1234"})
            with urlopen(req_audit, timeout=3.0) as resp:
                audit_json = json.loads(resp.read().decode("utf-8"))
                self.assertIn("[REDACTED]", json.dumps(audit_json))
                self.assertNotIn("sk-verysecretkeyvalue12345678", json.dumps(audit_json))

            req = Request(
                f"http://127.0.0.1:{port}/v2/approvals/delete/propose",
                data=json.dumps({
                    "target_path": str(secret_sample),
                    "reason": "Uji gerbang hapus dari APK",
                }).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": "Bearer test-token-control-server-1234"},
                method="POST",
            )
            with urlopen(req, timeout=3.0) as resp:
                propose_json = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(propose_json["ok"])
                self.assertEqual(propose_json["approval"]["status"], "PENDING_OWNER_APPROVAL")
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
