"""Tes Executor F9: policy, approval, batas operasi, dan ringkasan aman."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from agents.executor import Executor, ExecutorError, safe_result_summary
from agents.models import PlanStep
from runtime.agent_runtime import AgentRuntime
from runtime.tool_registry import ToolRegistry


class ExecutorTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.read_handler = Mock(return_value="isi file rahasia")
        self.write_handler = Mock(return_value="berhasil")

        registry = ToolRegistry()
        registry.register("read_file", self.read_handler)
        registry.register("write_file", self.write_handler)

        self.runtime = AgentRuntime(
            registry=registry,
            audit_path=Path(self.temp.name) / "audit.jsonl",
        )
        self.executor = Executor(self.runtime, max_operations=3)

    def test_read_step_executes_through_runtime(self):
        step = PlanStep(
            id="s1",
            description="Baca file",
            tool="read_file",
            arguments={"path": "/tmp/a.txt"},
        )

        prepared = self.executor.begin(step)
        record = self.executor.complete(prepared)

        self.assertEqual(record.status, "completed")
        self.assertTrue(record.result_summary.startswith("text:"))
        self.read_handler.assert_called_once_with(path="/tmp/a.txt")

    def test_write_step_waits_and_cannot_complete_without_approval(self):
        step = PlanStep(
            id="s1",
            description="Tulis file",
            tool="write_file",
            arguments={"path": "/tmp/a.txt", "content": "Halo"},
        )

        prepared = self.executor.begin(step)

        self.assertEqual(prepared["status"], "waiting_approval")
        with self.assertRaises(ExecutorError):
            self.executor.complete(prepared)
        self.write_handler.assert_not_called()

    def test_wrong_approval_id_does_not_execute(self):
        step = PlanStep(
            id="s1",
            description="Tulis file",
            tool="write_file",
            arguments={"path": "/tmp/a.txt", "content": "Halo"},
        )
        prepared = self.executor.begin(step)

        with self.assertRaises(ExecutorError):
            self.executor.approve_and_complete(prepared, "salah")

        self.write_handler.assert_not_called()

    def test_rejected_approval_never_executes(self):
        step = PlanStep(
            id="s1",
            description="Tulis file",
            tool="write_file",
            arguments={"path": "/tmp/a.txt", "content": "Halo"},
        )
        prepared = self.executor.begin(step)

        self.executor.reject(prepared, prepared["approval_id"])

        record = self.executor.approve_and_complete(
            prepared,
            prepared["approval_id"],
        )
        self.assertEqual(record.status, "failed")
        self.write_handler.assert_not_called()

    def test_unregistered_tool_is_rejected(self):
        step = PlanStep(
            id="s1",
            description="Hapus file",
            tool="delete_file",
            arguments={"path": "/tmp/a.txt"},
        )

        with self.assertRaises(ExecutorError):
            self.executor.begin(step)

    def test_operation_limit(self):
        executor = Executor(self.runtime, max_operations=1)
        step = PlanStep(
            id="s1",
            description="Baca",
            tool="read_file",
            arguments={"path": "/tmp/a.txt"},
        )

        executor.begin(step)

        with self.assertRaises(ExecutorError):
            executor.begin(step)

    def test_safe_summary_does_not_include_raw_text(self):
        summary = safe_result_summary("konten sangat rahasia")

        self.assertNotIn("konten sangat rahasia", summary)
        self.assertTrue(summary.startswith("text:"))


if __name__ == "__main__":
    unittest.main()
