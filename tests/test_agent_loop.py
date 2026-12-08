"""Pengujian siklus Agent Loop tanpa API sungguhan."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from agents.agent_loop import AgentLoop, AgentLoopError
from runtime.agent_runtime import AgentRuntime
from runtime.llm_client import LLMClient
from runtime.tool_registry import ToolRegistry
from runtime.task_manager import TaskStatus


class AgentLoopTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.read_handler = Mock(return_value="Isi file contoh")
        self.write_handler = Mock(return_value="File berhasil ditulis")

        registry = ToolRegistry()
        registry.register("read_file", self.read_handler)
        registry.register("write_file", self.write_handler)

        self.fake_provider = Mock()

        client = LLMClient(
            provider=self.fake_provider,
            model="mock-model",
        )

        runtime = AgentRuntime(
            registry=registry,
            audit_path=Path(self.temp.name) / "audit.jsonl",
            llm_client=client,
        )

        self.loop = AgentLoop(runtime=runtime, max_iterations=5)
        self.runtime = runtime

    def set_responses(self, *contents):
        self.fake_provider.complete.side_effect = [
            Mock(
                content=content,
                model="mock-model",
                finish_reason="stop",
                usage={"total_tokens": 10},
            )
            for content in contents
        ]

    def test_system_prompt_lists_only_registered_tools_and_schema(self):
        prompt = self.loop._build_system_prompt()

        self.assertIn('"read_file"', prompt)
        self.assertIn('"write_file"', prompt)
        self.assertIn('"path": "str"', prompt)
        self.assertIn('"content": "str"', prompt)
        self.assertIn('"permission": "require_approval"', prompt)
        self.assertNotIn('"edit_file"', prompt)

    def test_final_answer_completes_session(self):
        self.set_responses('{"final":"Halo pengguna"}')

        result = self.loop.start("Sapa saya")

        self.assertEqual(result.status, "completed")
        self.assertEqual(result.content, "Halo pengguna")
        self.assertEqual(result.iterations, 1)

    def test_read_tool_then_final_answer(self):
        self.set_responses(
            '{"tool":"read_file","arguments":{"path":"/tmp/contoh.txt"}}',
            '{"final":"File berisi informasi contoh"}',
        )

        result = self.loop.start("Baca file contoh")

        self.assertEqual(result.status, "completed")
        self.assertEqual(self.read_handler.call_count, 1)

        messages = self.loop.get_session(result.session_id).messages
        self.assertTrue(
            any(
                "DATA TIDAK TERCAYA" in str(message.get("content", ""))
                for message in messages
            )
        )

    def test_write_waits_for_approval(self):
        self.set_responses(
            '{"tool":"write_file","arguments":{"path":"/tmp/contoh.txt","content":"Halo"}}'
        )

        result = self.loop.start("Tulis Halo ke file")

        self.assertEqual(result.status, "waiting_approval")
        self.assertIsNotNone(result.approval_id)
        self.assertIsNotNone(result.task_id)
        self.write_handler.assert_not_called()

    def test_approved_write_executes_then_completes(self):
        self.set_responses(
            '{"tool":"write_file","arguments":{"path":"/tmp/contoh.txt","content":"Halo"}}',
            '{"final":"Penulisan selesai"}',
        )

        pending = self.loop.start("Tulis Halo ke file")
        self.assertEqual(pending.status, "waiting_approval")
        self.write_handler.assert_not_called()

        result = self.loop.resume(
            pending.session_id,
            pending.approval_id,
        )

        self.assertEqual(result.status, "completed")
        self.assertEqual(result.content, "Penulisan selesai")
        self.write_handler.assert_called_once_with(
            path="/tmp/contoh.txt",
            content="Halo",
        )

    def test_rejected_write_never_executes(self):
        self.set_responses(
            '{"tool":"write_file","arguments":{"path":"/tmp/contoh.txt","content":"Rahasia"}}'
        )

        pending = self.loop.start("Tulis sesuatu")

        result = self.loop.reject(
            pending.session_id,
            pending.approval_id,
        )

        self.assertEqual(result.status, "rejected")
        self.write_handler.assert_not_called()

        task = self.runtime.tasks.get_task(pending.task_id)
        self.assertEqual(task.status, TaskStatus.FAILED)

    def test_wrong_approval_id_does_not_execute(self):
        self.set_responses(
            '{"tool":"write_file","arguments":{"path":"/tmp/contoh.txt","content":"Halo"}}'
        )

        pending = self.loop.start("Tulis Halo")

        with self.assertRaises(AgentLoopError):
            self.loop.resume(pending.session_id, "approval-yang-salah")

        self.write_handler.assert_not_called()
        self.assertEqual(
            self.loop.get_session(pending.session_id).status,
            "waiting_approval",
        )

    def test_invalid_json_fails_without_running_tool(self):
        self.set_responses("Ini bukan JSON")

        result = self.loop.start("Lakukan tugas")

        self.assertEqual(result.status, "failed")
        self.read_handler.assert_not_called()
        self.write_handler.assert_not_called()
        self.assertEqual(self.runtime.tasks.list_tasks(), [])

    def test_iteration_limit_stops_loop(self):
        action = (
            '{"tool":"read_file",'
            '"arguments":{"path":"/tmp/contoh.txt"}}'
        )
        self.set_responses(action, action, '{"final":"Tidak boleh tercapai"}')

        loop = AgentLoop(runtime=self.runtime, max_iterations=2)
        result = loop.start("Baca berulang")

        self.assertEqual(result.status, "iteration_limit")
        self.assertEqual(result.iterations, 2)
        self.assertEqual(self.read_handler.call_count, 2)
        self.assertEqual(self.fake_provider.complete.call_count, 2)

    def test_tool_result_is_truncated(self):
        result = self.loop._serialize_tool_result("A" * 20_000)

        self.assertLess(
            len(result),
            self.loop.MAX_TOOL_RESULT_SIZE + 100,
        )
        self.assertIn("HASIL DIPOTONG", result)


if __name__ == "__main__":
    unittest.main()
