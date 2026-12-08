"""Pengujian integrasi JSON Parser dengan AgentRuntime."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from runtime.agent_runtime import AgentRuntime, AgentRuntimeError
from runtime.tool_registry import ToolRegistry


class ActionRuntimeTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.read_handler = Mock(return_value="isi file")
        self.write_handler = Mock(return_value="berhasil")

        registry = ToolRegistry()
        registry.register("read_file", self.read_handler)
        registry.register("write_file", self.write_handler)

        self.runtime = AgentRuntime(
            registry=registry,
            audit_path=Path(self.temp.name) / "audit.jsonl",
        )

    def test_valid_read_is_prepared_without_execution(self):
        raw = json.dumps({
            "tool": "read_file",
            "arguments": {"path": "/tmp/a.txt"},
        })

        prepared = self.runtime.prepare_from_json("Baca file", raw)

        self.assertEqual(prepared["status"], "ready")
        self.read_handler.assert_not_called()

    def test_read_executes_only_when_requested(self):
        raw = json.dumps({
            "tool": "read_file",
            "arguments": {"path": "/tmp/a.txt"},
        })

        prepared = self.runtime.prepare_from_json("Baca file", raw)
        result = self.runtime.execute_prepared(prepared["task_id"])

        self.assertEqual(result, "isi file")
        self.read_handler.assert_called_once_with(path="/tmp/a.txt")

    def test_write_waits_for_approval(self):
        raw = json.dumps({
            "tool": "write_file",
            "arguments": {
                "path": "/tmp/a.txt",
                "content": "Halo",
            },
        })

        prepared = self.runtime.prepare_from_json("Tulis file", raw)

        self.assertEqual(prepared["status"], "waiting_approval")
        self.assertIsNotNone(prepared["approval_id"])
        self.write_handler.assert_not_called()

    def test_approved_write_executes_prepared_action(self):
        raw = json.dumps({
            "tool": "write_file",
            "arguments": {
                "path": "/tmp/a.txt",
                "content": "Halo",
            },
        })

        prepared = self.runtime.prepare_from_json("Tulis file", raw)
        self.runtime.approve(prepared["approval_id"])

        result = self.runtime.execute_prepared(
            prepared["task_id"],
            approval_id=prepared["approval_id"],
        )

        self.assertEqual(result, "berhasil")
        self.write_handler.assert_called_once_with(
            path="/tmp/a.txt",
            content="Halo",
        )

    def test_approved_write_rejects_changed_arguments(self):
        raw = json.dumps({
            "tool": "write_file",
            "arguments": {
                "path": "/tmp/a.txt",
                "content": "Halo",
            },
        })

        prepared = self.runtime.prepare_from_json("Tulis file", raw)
        self.runtime.approve(prepared["approval_id"])

        with self.assertRaises(AgentRuntimeError):
            self.runtime.execute(
                prepared["task_id"],
                "write_file",
                {"path": "/tmp/a.txt", "content": "Konten berbeda"},
                approval_id=prepared["approval_id"],
            )

        self.write_handler.assert_not_called()

    def test_invalid_json_creates_no_task(self):
        with self.assertRaises(AgentRuntimeError):
            self.runtime.prepare_from_json("Tugas rusak", '{"tool":')

        self.assertEqual(self.runtime.tasks.list_tasks(), [])
        self.read_handler.assert_not_called()

    def test_unknown_tool_creates_no_task(self):
        raw = json.dumps({
            "tool": "delete_file",
            "arguments": {"path": "/tmp/a.txt"},
        })

        with self.assertRaises(AgentRuntimeError):
            self.runtime.prepare_from_json("Hapus file", raw)

        self.assertEqual(self.runtime.tasks.list_tasks(), [])

    def test_unprepared_task_cannot_execute(self):
        with self.assertRaises(AgentRuntimeError):
            self.runtime.execute_prepared("task-tidak-dikenal")

        self.read_handler.assert_not_called()

    def test_rejected_json_is_not_logged_as_raw_content(self):
        secret = "KONTEN-RAHASIA-123"
        raw = '{"tool":"read_file","arguments":{"path":"' + secret

        with self.assertRaises(AgentRuntimeError):
            self.runtime.prepare_from_json("Tugas rusak", raw)

        audit = Path(self.temp.name) / "audit.jsonl"
        contents = audit.read_text(encoding="utf-8")

        self.assertNotIn(secret, contents)
        self.assertIn("action_json_rejected", contents)


if __name__ == "__main__":
    unittest.main()
