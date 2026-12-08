"""Tes integrasi Policy Engine dengan AgentRuntime."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from runtime.agent_runtime import AgentRuntime, AgentRuntimeError
from runtime.tool_registry import ToolRegistry


class PolicyIntegrationTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.read_handler = Mock(return_value="isi contoh")
        self.write_handler = Mock(return_value="berhasil")

        registry = ToolRegistry()
        registry.register("read_file", self.read_handler)
        registry.register("write_file", self.write_handler)

        self.runtime = AgentRuntime(
            registry=registry,
            audit_path=Path(self.temp.name) / "audit.jsonl",
        )

    def test_unknown_tool_is_denied_before_task_creation(self):
        with self.assertRaises(AgentRuntimeError):
            self.runtime.prepare(
                "Tugas tidak dikenal",
                "delete_file",
                {"path": "/tmp/a.txt"},
            )

        self.assertEqual(self.runtime.tasks.list_tasks(), [])

    def test_registered_edit_handler_is_not_exposed_or_executable(self):
        registry = ToolRegistry()
        edit_handler = Mock(return_value="edited")
        registry.register("edit_file", edit_handler)
        runtime = AgentRuntime(
            registry=registry,
            audit_path=Path(self.temp.name) / "edit-audit.jsonl",
        )

        self.assertNotIn("edit_file", runtime.list_tools())
        with self.assertRaises(AgentRuntimeError):
            runtime.prepare(
                "Edit file",
                "edit_file",
                {
                    "path": "/tmp/a.txt",
                    "old_text": "old",
                    "new_text": "new",
                },
            )
        edit_handler.assert_not_called()

    def test_read_tool_runs_without_approval(self):
        prepared = self.runtime.prepare(
            "Baca file",
            "read_file",
            {"path": "/tmp/a.txt"},
        )

        self.assertEqual(prepared["status"], "ready")
        self.assertIsNone(prepared["approval_id"])

        result = self.runtime.execute(
            prepared["task_id"],
            "read_file",
            {"path": "/tmp/a.txt"},
        )

        self.assertEqual(result, "isi contoh")
        self.read_handler.assert_called_once_with(
            path="/tmp/a.txt"
        )

    def test_read_action_is_bound_to_prepared_arguments(self):
        prepared = self.runtime.prepare(
            "Baca file",
            "read_file",
            {"path": "/tmp/approved.txt"},
        )

        with self.assertRaises(AgentRuntimeError):
            self.runtime.execute(
                prepared["task_id"],
                "read_file",
                {"path": "/tmp/other.txt"},
            )

        self.read_handler.assert_not_called()

    def test_unprepared_task_cannot_execute_registered_read_tool(self):
        task = self.runtime.tasks.create_task("synthetic task")
        from runtime.task_manager import TaskStatus

        self.runtime.tasks.transition(task.id, TaskStatus.PLANNING)

        with self.assertRaises(AgentRuntimeError):
            self.runtime.execute(
                task.id,
                "read_file",
                {"path": "/tmp/a.txt"},
            )

        self.read_handler.assert_not_called()

    def test_write_without_approval_is_blocked(self):
        prepared = self.runtime.prepare(
            "Tulis file",
            "write_file",
            {"path": "/tmp/a.txt", "content": "rahasia"},
        )

        with self.assertRaises(AgentRuntimeError):
            self.runtime.execute(
                prepared["task_id"],
                "write_file",
                {"path": "/tmp/a.txt", "content": "rahasia"},
            )

        self.write_handler.assert_not_called()

    def test_approved_write_runs(self):
        arguments = {
            "path": "/tmp/a.txt",
            "content": "konten uji",
        }

        prepared = self.runtime.prepare(
            "Tulis file",
            "write_file",
            arguments,
        )

        self.runtime.approve(prepared["approval_id"])

        result = self.runtime.execute(
            prepared["task_id"],
            "write_file",
            arguments,
            approval_id=prepared["approval_id"],
        )

        self.assertEqual(result, "berhasil")
        self.write_handler.assert_called_once_with(**arguments)

    def test_modified_arguments_are_blocked(self):
        original = {
            "path": "/tmp/a.txt",
            "content": "konten awal",
        }

        prepared = self.runtime.prepare(
            "Tulis file",
            "write_file",
            original,
        )

        self.runtime.approve(prepared["approval_id"])

        modified = {
            "path": "/tmp/a.txt",
            "content": "konten berbeda",
        }

        with self.assertRaises(AgentRuntimeError):
            self.runtime.execute(
                prepared["task_id"],
                "write_file",
                modified,
                approval_id=prepared["approval_id"],
            )

        self.write_handler.assert_not_called()

    def test_approval_cannot_be_reused(self):
        arguments = {
            "path": "/tmp/a.txt",
            "content": "sekali saja",
        }

        prepared = self.runtime.prepare(
            "Tulis file",
            "write_file",
            arguments,
        )

        approval_id = prepared["approval_id"]
        self.runtime.approve(approval_id)

        self.runtime.execute(
            prepared["task_id"],
            "write_file",
            arguments,
            approval_id=approval_id,
        )

        with self.assertRaises(AgentRuntimeError):
            self.runtime.execute(
                prepared["task_id"],
                "write_file",
                arguments,
                approval_id=approval_id,
            )

        self.assertEqual(self.write_handler.call_count, 1)

    def test_invalid_arguments_never_reach_handler(self):
        prepared = self.runtime.prepare(
            "Baca file",
            "read_file",
            {"path": "/tmp/a.txt"},
        )

        with self.assertRaises(AgentRuntimeError):
            self.runtime.execute(
                prepared["task_id"],
                "read_file",
                {
                    "path": "/tmp/a.txt",
                    "extra": "tidak diizinkan",
                },
            )

        self.read_handler.assert_not_called()

    def test_audit_does_not_contain_file_content(self):
        secret = "KONTEN-RAHASIA-UNTUK-PENGUJIAN"

        prepared = self.runtime.prepare(
            "Tulis file",
            "write_file",
            {"path": "/tmp/a.txt", "content": secret},
        )

        self.runtime.approve(prepared["approval_id"])

        self.runtime.execute(
            prepared["task_id"],
            "write_file",
            {"path": "/tmp/a.txt", "content": secret},
            approval_id=prepared["approval_id"],
        )

        audit_text = (
            Path(self.temp.name) / "audit.jsonl"
        ).read_text(encoding="utf-8")

        self.assertNotIn(secret, audit_text)


    def test_cancelled_task_does_not_consume_approval(self):
        arguments = {
            "path": "/tmp/a.txt",
            "content": "konten uji",
        }

        prepared = self.runtime.prepare(
            "Tulis file",
            "write_file",
            arguments,
        )

        approval_id = prepared["approval_id"]
        self.runtime.approve(approval_id)

        from runtime.task_manager import TaskStatus
        self.runtime.tasks.transition(
            prepared["task_id"],
            TaskStatus.CANCELLED,
        )

        with self.assertRaises(AgentRuntimeError):
            self.runtime.execute(
                prepared["task_id"],
                "write_file",
                arguments,
                approval_id=approval_id,
            )

        self.assertNotIn(approval_id, self.runtime._consumed)
        self.write_handler.assert_not_called()

    def test_rejected_approval_blocks_execution(self):
        arguments = {
            "path": "/tmp/a.txt",
            "content": "konten uji",
        }

        prepared = self.runtime.prepare(
            "Tulis file",
            "write_file",
            arguments,
        )

        approval_id = prepared["approval_id"]

        self.runtime.reject(approval_id)

        with self.assertRaises(AgentRuntimeError):
            self.runtime.execute(
                prepared["task_id"],
                "write_file",
                arguments,
                approval_id=approval_id,
            )

        self.write_handler.assert_not_called()


if __name__ == "__main__":
    unittest.main()
