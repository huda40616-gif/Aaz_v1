"""Tes integrasi CLI Multi-Agent F10 tanpa provider eksternal."""

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from agents.models import (
    OrchestrationRecord,
    Plan,
    PlanStep,
    VerificationResult,
)
from agents.orchestrator import (
    MultiAgentOrchestrator,
    OrchestrationResult,
    OrchestratorConfig,
)
from memory.task_memory import TaskMemory
from runtime.agent_runtime import AgentRuntime
from runtime.cli import (
    _handle_multi_result,
    _multi_approval_details,
    run_chatbot,
)
from runtime.tool_registry import ToolRegistry


class FakePlanPlanner:
    def __init__(self, plan):
        self.plan_value = plan

    def plan(self, goal, registered_tools):
        return self.plan_value


class FakeVerifierPass:
    """Stub only the verifier result for the CLI approval-preview test."""

    def verify(self, *, task_id, plan, records, audit_events):
        return VerificationResult(status="PASS", findings=[])


class FakeOrchestrator:
    def __init__(self):
        self.plan = Plan(
            goal="Tujuan",
            steps=(
                PlanStep(
                    id="s1",
                    description="Analisis",
                    tool=None,
                ),
            ),
        )
        self.record = OrchestrationRecord(
            task_id="task-1",
            goal="Tujuan",
            status="completed",
            plan=self.plan,
        )
        self.failed_record = OrchestrationRecord(
            task_id="task-2",
            goal="Tugas gagal",
            status="failed",
            plan=self.plan,
            error_type="timeout",
            error="Batas waktu tercapai.",
        )
        self.pending_record = OrchestrationRecord(
            task_id="task-3",
            goal="Menunggu approval",
            status="waiting_approval",
            plan=self.plan,
            pending_approval_id="approval-9",
            pending_step=PlanStep(
                id="s1",
                description="Tulis",
                tool="write_file",
            ),
        )
        self.records = {
            self.record.task_id: self.record,
            self.failed_record.task_id: self.failed_record,
            self.pending_record.task_id: self.pending_record,
        }
        self.rejected = []

    def submit(self, goal):
        return OrchestrationResult(
            task_id="task-1",
            status="completed",
            content="Ringkasan hasil",
            review_status="PASS",
            verification_status="PASS",
            step_count=1,
            completed_steps=1,
        )

    def list_tasks(self):
        return list(self.records.values())

    def get_task(self, task_id):
        return self.records[task_id]

    def task_result(self, task_id):
        record = self.records[task_id]
        return OrchestrationResult(
            task_id=record.task_id,
            status=record.status,
            content="Ringkasan hasil" if record.status == "completed" else None,
            error=record.error,
            error_type=record.error_type,
            review_status="PASS" if record.status == "completed" else None,
            verification_status=(
                "PASS" if record.status == "completed" else None
            ),
            step_count=1,
            completed_steps=1 if record.status == "completed" else 0,
        )

    def cancel(self, task_id):
        return True

    def reject(self, approval_id):
        self.rejected.append(approval_id)
        return OrchestrationResult(
            task_id="task-1",
            status="failed",
            error="ditolak",
            error_type="approval_rejected",
        )


class CLIMultiAgentTests(unittest.TestCase):

    def test_multi_commands_are_routed(self):
        answers = iter([
            "/agents",
            "/multi Tujuan",
            "/tasks",
            "/task task-1",
            "/cancel task-1",
            "/exit",
        ])
        orchestrator = FakeOrchestrator()
        loop = SimpleNamespace(start=Mock(), send=Mock())
        output = io.StringIO()

        with redirect_stdout(output):
            run_chatbot(
                loop=loop,
                input_fn=lambda _prompt: next(answers),
                orchestrator=orchestrator,
            )

        rendered = output.getvalue()
        self.assertIn("PERAN AGEN", rendered)
        self.assertIn("HASIL MULTI-AGENT", rendered)
        self.assertIn("Ringkasan hasil", rendered)
        self.assertIn("RIWAYAT TASK MULTI-AGENT", rendered)
        self.assertIn("DETAIL TASK MULTI-AGENT", rendered)
        self.assertIn("Task dibatalkan", rendered)
        loop.start.assert_not_called()

    def test_progress_result_failures_approvals_and_run_commands(self):
        answers = iter([
            "/agents",
            "/failures",
            "/approvals",
            "/progress task-1",
            "/result task-1",
            "/run Tujuan baru",
            "/exit",
        ])
        orchestrator = FakeOrchestrator()
        loop = SimpleNamespace(start=Mock(), send=Mock())
        output = io.StringIO()

        with redirect_stdout(output):
            run_chatbot(
                loop=loop,
                input_fn=lambda _prompt: next(answers),
                orchestrator=orchestrator,
            )

        rendered = output.getvalue()
        self.assertIn("TASK GAGAL", rendered)
        self.assertIn("Tugas gagal", rendered)
        self.assertIn("APPROVAL MENUNGGU", rendered)
        self.assertIn("approval-9", rendered)
        self.assertIn("PROGRES TASK MULTI-AGENT", rendered)
        self.assertIn("HASIL AKHIR TASK", rendered)
        self.assertIn("HASIL MULTI-AGENT", rendered)
        self.assertIn("Task aktif", rendered)
        loop.start.assert_not_called()

    def test_waiting_approval_rejection_is_handled(self):
        orchestrator = FakeOrchestrator()
        pending = OrchestrationResult(
            task_id="task-1",
            status="waiting_approval",
            approval_id="approval-1",
            subtask_id="sub-1",
        )

        with patch("runtime.cli._multi_approval_details", return_value=True):
            output = io.StringIO()
            with redirect_stdout(output):
                _handle_multi_result(
                    orchestrator,
                    pending,
                    lambda _prompt: "n",
                )

        self.assertEqual(orchestrator.rejected, ["approval-1"])
        self.assertIn("failed", output.getvalue())

    def test_failed_preview_rejects_without_prompt(self):
        orchestrator = FakeOrchestrator()
        pending = OrchestrationResult(
            task_id="task-1",
            status="waiting_approval",
            approval_id="approval-1",
            subtask_id="sub-1",
        )
        input_fn = Mock()

        with patch("runtime.cli._multi_approval_details", return_value=False):
            with redirect_stdout(io.StringIO()):
                _handle_multi_result(orchestrator, pending, input_fn)

        input_fn.assert_not_called()
        self.assertEqual(orchestrator.rejected, ["approval-1"])


class RealMultiApprovalPreviewTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.write_handler = Mock(return_value="berhasil")

        registry = ToolRegistry()
        registry.register("write_file", self.write_handler)
        registry.register("read_file", Mock(return_value="data"))

        self.runtime = AgentRuntime(
            registry=registry,
            audit_path=self.base / "audit.jsonl",
        )
        self.plan = Plan(
            goal="Tulis",
            steps=(
                PlanStep(
                    id="s1",
                    description="Tulis hasil",
                    tool="write_file",
                    arguments={
                        "path": "hasil.txt",
                        "content": "Halo",
                    },
                ),
            ),
        )
        self.orchestrator = MultiAgentOrchestrator(
            runtime=self.runtime,
            planner=FakePlanPlanner(self.plan),
            verifier=FakeVerifierPass(),
            memory=TaskMemory(self.base / "memory.sqlite3"),
            config=OrchestratorConfig(max_retries=0),
            research_root=self.base,
        )

    def test_preview_reads_prepared_arguments_and_approval_executes(self):
        pending = self.orchestrator.submit("Tulis hasil")
        self.assertEqual(pending.status, "waiting_approval")

        output = io.StringIO()
        with redirect_stdout(output):
            ok = _multi_approval_details(self.orchestrator, pending)

        self.assertTrue(ok)
        rendered = output.getvalue()
        self.assertIn("write_file", rendered)
        self.assertIn("Halo", rendered)

        completed = self.orchestrator.approve(pending.approval_id)

        self.assertEqual(completed.status, "completed")
        self.write_handler.assert_called_once_with(
            path="hasil.txt",
            content="Halo",
        )

    def test_preview_fails_closed_for_unknown_task(self):
        pending = OrchestrationResult(
            task_id="tidak-ada",
            status="waiting_approval",
            approval_id="approval-x",
            subtask_id="sub-x",
        )

        with redirect_stdout(io.StringIO()):
            ok = _multi_approval_details(self.orchestrator, pending)

        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
