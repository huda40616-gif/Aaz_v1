"""Tes persistence task, approval, recovery, dan integritas F11."""

import sqlite3
import stat
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

from agents.executor import Executor
from agents.models import PlanStep
from runtime.agent_runtime import AgentRuntime, AgentRuntimeError
from runtime.persistence import PersistenceStore
from runtime.task_manager import TaskError, TaskManager, TaskStatus
from runtime.tool_registry import ToolRegistry
from security.approval import ApprovalError, ApprovalManager, ApprovalStatus


TEST_TMP_ROOT = Path(__file__).resolve().parent.parent / "workspace" / "test-tmp"


class PersistenceTestCase(unittest.TestCase):

    def setUp(self):
        TEST_TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=TEST_TMP_ROOT)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.database = self.base / "f11.sqlite3"
        self.store = PersistenceStore(self.database)

    def runtime(self, registry=None):
        return AgentRuntime(
            registry=registry,
            audit_path=self.base / "audit.jsonl",
            store=self.store,
        )


class TaskPersistenceTests(PersistenceTestCase):

    def test_database_file_is_owner_only(self):
        self.assertTrue(self.database.exists())
        self.assertEqual(
            stat.S_IMODE(self.database.stat().st_mode),
            0o600,
        )

    def test_tasks_are_restored_with_terminal_status(self):
        manager = TaskManager(self.store)
        completed = manager.create_task("Selesai")
        failed = manager.create_task("Gagal")
        manager.transition(completed.id, TaskStatus.PLANNING)
        manager.transition(completed.id, TaskStatus.RUNNING)
        manager.transition(completed.id, TaskStatus.COMPLETED, result="ok")
        manager.transition(failed.id, TaskStatus.PLANNING)
        manager.transition(failed.id, TaskStatus.FAILED, result="error")

        restored = TaskManager(self.store)

        self.assertEqual(
            restored.get_task(completed.id).status,
            TaskStatus.COMPLETED,
        )
        self.assertEqual(
            restored.get_task(failed.id).status,
            TaskStatus.FAILED,
        )

    def test_running_and_planning_tasks_become_interrupted_or_recovery(self):
        manager = TaskManager(self.store)
        running = manager.create_task("Sedang berjalan")
        planning = manager.create_task("Masih merencanakan")
        waiting = manager.create_task("Menunggu approval")
        manager.transition(running.id, TaskStatus.PLANNING)
        manager.transition(running.id, TaskStatus.RUNNING)
        manager.transition(planning.id, TaskStatus.PLANNING)
        manager.transition(waiting.id, TaskStatus.PLANNING)
        manager.transition(waiting.id, TaskStatus.WAITING_APPROVAL)

        restored = TaskManager(self.store)

        self.assertEqual(
            restored.get_task(running.id).status,
            TaskStatus.INTERRUPTED,
        )
        self.assertEqual(
            restored.get_task(planning.id).status,
            TaskStatus.RECOVERY_REQUIRED,
        )
        self.assertEqual(
            restored.get_task(waiting.id).status,
            TaskStatus.RECOVERY_REQUIRED,
        )
        for task in (running, planning, waiting):
            self.assertIsNotNone(
                restored.get_task(task.id).recovery_reason
            )

    def test_pending_task_is_restored_but_not_executed(self):
        manager = TaskManager(self.store)
        task = manager.create_task("Pending")

        restored = TaskManager(self.store)

        self.assertEqual(restored.get_task(task.id).status, TaskStatus.PENDING)
        self.assertEqual(
            [item.id for item in restored.queued_tasks()],
            [task.id],
        )

    def test_invalid_task_status_is_recovery_required(self):
        connection = sqlite3.connect(self.database)
        connection.execute(
            "INSERT INTO tasks(task_id, description, status, created_at, "
            "updated_at, metadata_json) VALUES (?, ?, ?, ?, ?, ?)",
            ("bad-1", "Rusak", "status-tidak-dikenal", "x", "x", "{bukan}"),
        )
        connection.commit()
        connection.close()

        manager = TaskManager(self.store)
        task = manager.get_task("bad-1")

        self.assertEqual(task.status, TaskStatus.RECOVERY_REQUIRED)
        self.assertEqual(task.metadata, {})

    def test_unknown_task_id_is_rejected(self):
        manager = TaskManager(self.store)

        with self.assertRaises(TaskError):
            manager.get_task("tidak-dikenal")

    def test_invalid_transition_is_rejected_and_not_persisted(self):
        manager = TaskManager(self.store)
        task = manager.create_task("Uji")

        with self.assertRaises(TaskError):
            manager.transition(task.id, TaskStatus.COMPLETED)

        restored = TaskManager(self.store)
        self.assertEqual(restored.get_task(task.id).status, TaskStatus.PENDING)


class ApprovalPersistenceTests(PersistenceTestCase):

    def test_pending_approval_survives_restart(self):
        manager = ApprovalManager(self.store)
        approval = manager.request("write_file", "fingerprint", task_id="t1")

        restored = ApprovalManager(self.store)
        item = restored.get(approval.id)

        self.assertEqual(item.status, ApprovalStatus.PENDING)
        self.assertEqual(item.task_id, "t1")

    def test_approved_unused_approval_expires_on_recovery(self):
        manager = ApprovalManager(self.store)
        approval = manager.request("write_file", "fingerprint", task_id="t1")
        manager.decide(approval.id, ApprovalStatus.APPROVED)

        restored = ApprovalManager(self.store)
        item = restored.get(approval.id)

        self.assertEqual(item.status, ApprovalStatus.EXPIRED)
        with self.assertRaises(ApprovalError):
            restored.require_approved(approval.id)

    def test_consumed_approval_cannot_be_reused_after_restart(self):
        manager = ApprovalManager(self.store)
        approval = manager.request("write_file", "fingerprint", task_id="t1")
        manager.decide(approval.id, ApprovalStatus.APPROVED)
        manager.consume(approval.id)

        restored = ApprovalManager(self.store)
        item = restored.get(approval.id)

        self.assertIsNotNone(item.consumed_at)
        with self.assertRaises(ApprovalError):
            restored.require_approved(approval.id)

    def test_rejected_approval_survives_restart(self):
        manager = ApprovalManager(self.store)
        approval = manager.request("write_file", "fingerprint", task_id="t1")
        manager.decide(approval.id, ApprovalStatus.REJECTED)

        restored = ApprovalManager(self.store)

        self.assertEqual(
            restored.get(approval.id).status,
            ApprovalStatus.REJECTED,
        )

    def test_expired_approval_is_rejected(self):
        manager = ApprovalManager(self.store)
        approval = manager.request("write_file", "fingerprint", task_id="t1")
        expired = (
            datetime.now(timezone.utc) - timedelta(seconds=5)
        ).isoformat()
        self.store.save_approval(
            approval,
            task_id="t1",
            tool="write_file",
            fingerprint="fingerprint",
            expires_at=expired,
        )
        approval.expires_at = expired

        with self.assertRaises(ApprovalError):
            manager.decide(approval.id, ApprovalStatus.APPROVED)

        restored = ApprovalManager(self.store)
        self.assertEqual(
            restored.get(approval.id).status,
            ApprovalStatus.EXPIRED,
        )

    def test_unknown_approval_is_rejected(self):
        manager = ApprovalManager(self.store)

        with self.assertRaises(ApprovalError):
            manager.get("tidak-dikenal")


class RuntimeRecoveryTests(PersistenceTestCase):

    def setUp(self):
        super().setUp()
        self.handler = Mock(return_value="berhasil")
        self.registry = self.new_registry()

    def new_registry(self):
        registry = ToolRegistry()
        registry.register("write_file", self.handler)
        return registry

    def write_step(self, content="halo"):
        return PlanStep(
            id="s1",
            description="Tulis",
            tool="write_file",
            arguments={"path": "hasil.txt", "content": content},
        )

    def test_restart_does_not_repeat_dangerous_execution(self):
        first = self.runtime(self.registry)
        executor = Executor(first)
        prepared = executor.begin(self.write_step())
        first.approve(prepared["approval_id"])

        second = self.runtime(self.new_registry())

        with self.assertRaises(AgentRuntimeError):
            second.execute(
                prepared["task_id"],
                "write_file",
                {"path": "hasil.txt", "content": "halo"},
                approval_id=prepared["approval_id"],
            )

        self.handler.assert_not_called()
        self.assertEqual(
            second.approval_status(prepared["approval_id"]),
            ApprovalStatus.EXPIRED,
        )

    def test_approved_used_execution_is_not_replayed(self):
        first = self.runtime(self.registry)
        executor = Executor(first)
        prepared = executor.begin(self.write_step())
        first.approve(prepared["approval_id"])
        record = executor.complete_approved(
            prepared,
            prepared["approval_id"],
        )

        self.assertEqual(record.status, "completed")
        self.assertEqual(self.handler.call_count, 1)

        second = self.runtime(self.new_registry())
        self.assertTrue(second.approval_consumed(prepared["approval_id"]))
        with self.assertRaises(AgentRuntimeError):
            second.require_approved_action(
                prepared["task_id"],
                prepared["approval_id"],
            )

    def test_changed_arguments_after_approval_are_rejected(self):
        runtime = self.runtime(self.registry)
        executor = Executor(runtime)
        prepared = executor.begin(self.write_step())
        runtime.approve(prepared["approval_id"])

        with self.assertRaises(AgentRuntimeError):
            runtime.execute(
                prepared["task_id"],
                "write_file",
                {"path": "hasil.txt", "content": "berbeda"},
                approval_id=prepared["approval_id"],
            )

        self.handler.assert_not_called()


class CorruptDatabaseTests(PersistenceTestCase):

    def test_non_sqlite_file_fails_closed(self):
        broken = self.base / "broken.sqlite3"
        broken.write_text("bukan database sqlite", encoding="utf-8")

        with self.assertRaises(sqlite3.DatabaseError):
            PersistenceStore(broken)


if __name__ == "__main__":
    unittest.main()
