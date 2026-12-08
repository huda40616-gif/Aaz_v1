"""Tes timeout, cancellation kooperatif, dan status akhir F11."""

import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

from agents.executor import Executor
from agents.models import Plan, PlanStep
from agents.orchestrator import MultiAgentOrchestrator, OrchestratorConfig
from memory.task_memory import TaskMemory
from runtime.agent_runtime import AgentRuntime
from runtime.cancellation import (
    CancellationPending,
    CancellationRequested,
    CancellationToken,
    ExecutionTimeout,
    execute_with_token,
)
from runtime.task_manager import TaskStatus
from runtime.tool_registry import ToolRegistry


TEST_TMP_ROOT = Path(
    os.environ.get(
        "AGENTIC_AI_ZERO_TEST_TMP",
        Path(__file__).resolve().parent.parent / "workspace" / "test-tmp",
    )
)


class StaticPlanner:
    def __init__(self, plan: Plan) -> None:
        self._plan = plan

    def plan(self, goal, tools):
        return self._plan


class CancellationTokenTests(unittest.TestCase):

    def test_request_and_acknowledge_state(self):
        token = CancellationToken()
        self.assertFalse(token.requested)

        token.request("user")
        self.assertTrue(token.requested)
        self.assertEqual(token.state.value, "requested")

        with self.assertRaises(CancellationRequested):
            token.check()

        self.assertTrue(token.acknowledged)
        self.assertEqual(token.state.value, "acknowledged")

    def test_deadline_triggers_cooperative_cancellation(self):
        token = CancellationToken.with_timeout(0.05)

        def worker(cancel):
            while True:
                cancel.check()
                time.sleep(0.005)

        with self.assertRaises(ExecutionTimeout):
            execute_with_token(
                worker,
                token=token,
                timeout_seconds=0.05,
                grace_seconds=1.0,
            )

    def test_non_cooperative_tool_reports_pending(self):
        token = CancellationToken.with_timeout(0.05)

        def worker(cancel):
            time.sleep(0.5)
            return "selesai"

        with self.assertRaises(CancellationPending):
            execute_with_token(
                worker,
                token=token,
                timeout_seconds=0.05,
                grace_seconds=0.05,
            )

        self.assertTrue(token.failed)


class RuntimeCancellationTests(unittest.TestCase):

    def setUp(self):
        TEST_TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=TEST_TMP_ROOT)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def configure_runtime(self, tool_name, handler, *, supports_cancellation=False):
        self.registry = ToolRegistry()
        self.registry.register(
            tool_name,
            handler,
            supports_cancellation=supports_cancellation,
        )
        self.runtime = AgentRuntime(
            registry=self.registry,
            audit_path=self.base / "audit.jsonl",
            execution_timeout_seconds=5,
        )
        self.executor = Executor(self.runtime, max_operations=5)

    def read_step(self, step_id="s1", path="a.txt"):
        return PlanStep(
            id=step_id,
            description="Baca",
            tool="read_file",
            arguments={"path": path},
        )

    def test_cancellation_before_tool_runs(self):
        handler = Mock(return_value="isi")
        self.configure_runtime("read_file", handler)
        token = CancellationToken()
        token.request("user")

        with self.assertRaises(CancellationRequested):
            self.executor.begin(self.read_step(), cancellation=token)

        handler.assert_not_called()
        self.assertEqual(self.runtime.tasks.list_tasks(), [])

    def test_cancellation_during_cooperative_tool(self):
        started = threading.Event()

        def handler(path, cancellation=None):
            started.set()
            while True:
                cancellation.check()
                time.sleep(0.005)

        self.configure_runtime(
            "read_file", handler, supports_cancellation=True
        )
        prepared = self.executor.begin(self.read_step())
        token = CancellationToken.with_timeout(5)
        timer = threading.Timer(0.05, lambda: token.request("user"))
        timer.start()
        self.addCleanup(timer.cancel)

        with self.assertRaises(CancellationRequested):
            self.runtime.execute(
                prepared["task_id"],
                "read_file",
                {"path": "a.txt"},
                cancellation=token,
            )

        self.assertTrue(started.is_set())
        task = self.runtime.tasks.get_task(prepared["task_id"])
        self.assertEqual(task.status, TaskStatus.CANCELLED)
        events = [item["event"] for item in self.runtime.audit.read_events()]
        self.assertIn("tool_execution_cancelled", events)

    def test_cancellation_after_tool_completed_keeps_completed_status(self):
        handler = Mock(return_value="isi")
        self.configure_runtime("read_file", handler)
        prepared = self.executor.begin(self.read_step())
        token = CancellationToken.with_timeout(5)

        result = self.runtime.execute(
            prepared["task_id"],
            "read_file",
            {"path": "a.txt"},
            cancellation=token,
        )
        token.request("late")

        self.assertEqual(result, "isi")
        task = self.runtime.tasks.get_task(prepared["task_id"])
        self.assertEqual(task.status, TaskStatus.COMPLETED)

    def test_non_cooperative_tool_marks_cancellation_pending(self):
        def handler(path, cancellation=None):
            time.sleep(0.5)
            return "terlambat"

        self.configure_runtime(
            "read_file", handler, supports_cancellation=True
        )
        prepared = self.executor.begin(self.read_step())
        token = CancellationToken.with_timeout(0.05)

        with self.assertRaises(CancellationPending):
            self.runtime.execute(
                prepared["task_id"],
                "read_file",
                {"path": "a.txt"},
                cancellation=token,
            )

        task = self.runtime.tasks.get_task(prepared["task_id"])
        self.assertEqual(task.status, TaskStatus.CANCELLATION_PENDING)
        events = [
            item["event"] for item in self.runtime.audit.read_events()
        ]
        self.assertIn("tool_execution_cancellation_pending", events)

    def test_timeout_before_operation(self):
        handler = Mock(return_value="isi")
        self.configure_runtime("read_file", handler)
        prepared = self.executor.begin(self.read_step())
        token = CancellationToken(deadline=time.monotonic() - 1)

        with self.assertRaises(CancellationRequested):
            self.runtime.execute(
                prepared["task_id"],
                "read_file",
                {"path": "a.txt"},
                cancellation=token,
            )

        handler.assert_not_called()
        task = self.runtime.tasks.get_task(prepared["task_id"])
        self.assertEqual(task.status, TaskStatus.CANCELLED)

    def test_multiple_operations_stop_after_cancellation(self):
        handler = Mock(return_value="isi")
        self.configure_runtime("read_file", handler)
        first = self.executor.begin(self.read_step("s1"))
        first_record = self.executor.complete(first)
        self.assertEqual(first_record.status, "completed")

        token = CancellationToken()
        token.request("user")

        with self.assertRaises(CancellationRequested):
            self.executor.begin(self.read_step("s2"), cancellation=token)

        self.assertEqual(handler.call_count, 1)

    def test_cancel_while_waiting_approval_rejects_and_cancels(self):
        handler = Mock(return_value="berhasil")
        self.configure_runtime("write_file", handler)
        step = PlanStep(
            id="s1",
            description="Tulis",
            tool="write_file",
            arguments={"path": "a.txt", "content": "halo"},
        )
        prepared = self.executor.begin(step)
        self.assertEqual(prepared["status"], "waiting_approval")

        self.runtime.reject(prepared["approval_id"])

        task = self.runtime.tasks.get_task(prepared["task_id"])
        self.assertEqual(task.status, TaskStatus.FAILED)
        handler.assert_not_called()


class OrchestratorCancellationTests(unittest.TestCase):

    def setUp(self):
        TEST_TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=TEST_TMP_ROOT)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def configure_runtime(self, tool_name, handler, *, supports_cancellation=False):
        self.registry = ToolRegistry()
        self.registry.register(
            tool_name,
            handler,
            supports_cancellation=supports_cancellation,
        )
        self.runtime = AgentRuntime(
            registry=self.registry,
            audit_path=self.base / "audit.jsonl",
        )

    def make_orchestrator(self, plan):
        return MultiAgentOrchestrator(
            runtime=self.runtime,
            planner=StaticPlanner(plan),
            memory=TaskMemory(self.base / "memory.sqlite3"),
            config=OrchestratorConfig(
                max_steps=4,
                max_iterations=4,
                timeout_seconds=20,
                per_agent_timeout_seconds=10,
                max_retries=0,
            ),
            research_root=self.base,
        )

    def test_cancel_during_dependency_chain_does_not_run_next_step(self):
        calls = []
        started = threading.Event()

        def handler(path, cancellation=None):
            calls.append(path)
            started.set()
            while True:
                cancellation.check()
                time.sleep(0.005)

        self.configure_runtime(
            "read_file", handler, supports_cancellation=True
        )
        plan = Plan(
            goal="uji",
            steps=(
                PlanStep(
                    id="s1",
                    description="Baca satu",
                    tool="read_file",
                    arguments={"path": "a.txt"},
                ),
                PlanStep(
                    id="s2",
                    description="Baca dua",
                    tool="read_file",
                    arguments={"path": "b.txt"},
                    depends_on=("s1",),
                ),
            ),
        )
        orchestrator = self.make_orchestrator(plan)
        result_box = {}

        def run():
            result_box["result"] = orchestrator.submit("uji dependency")

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        self.assertTrue(started.wait(2.0))

        task_id = orchestrator.list_tasks()[0].task_id
        orchestrator.cancel(task_id)
        worker.join(5.0)

        self.assertFalse(worker.is_alive())
        result = result_box["result"]
        self.assertEqual(result.status, "cancelled")
        self.assertEqual(calls, ["a.txt"])

    def test_cancel_non_cooperative_tool_reports_pending_then_cancelled(self):
        started = threading.Event()

        def handler(path, cancellation=None):
            started.set()
            time.sleep(0.4)
            return "selesai"

        self.configure_runtime(
            "read_file", handler, supports_cancellation=True
        )
        plan = Plan(
            goal="uji",
            steps=(
                PlanStep(
                    id="s1",
                    description="Baca lambat",
                    tool="read_file",
                    arguments={"path": "a.txt"},
                ),
            ),
        )
        orchestrator = self.make_orchestrator(plan)
        result_box = {}

        def run():
            result_box["result"] = orchestrator.submit("uji lambat")

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        self.assertTrue(started.wait(2.0))
        task_id = orchestrator.list_tasks()[0].task_id
        orchestrator.cancel(task_id)

        # Status sementara tidak boleh mengklaim task sudah berhenti.
        record = orchestrator.get_task(task_id)
        self.assertIn(record.status, {"cancellation_pending", "running"})

        worker.join(5.0)
        self.assertFalse(worker.is_alive())
        self.assertEqual(result_box["result"].status, "cancelled")


if __name__ == "__main__":
    unittest.main()
