"""Tes Orchestrator Multi-Agent F9 tanpa provider eksternal."""

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock

from agents.models import (
    Plan,
    PlanStep,
    ResearchResult,
    ReviewResult,
    VerificationResult,
)
from agents.orchestrator import (
    AgentTimeoutError,
    MultiAgentOrchestrator,
    OrchestratorConfig,
    OrchestratorError,
    _run_with_timeout,
)
from agents.planner import PlanError
from memory.task_memory import TaskMemory
from providers.freellmapi import ProviderError
from runtime.agent_runtime import AgentRuntime
from runtime.task_manager import TaskStatus
from runtime.tool_registry import ToolRegistry


class FakePlanner:
    def __init__(self, plan=None, error=None):
        self.plan_value = plan
        self.error = error

    def plan(self, goal, registered_tools):
        if self.error:
            raise self.error
        return self.plan_value


class FakeResearcher:
    def __init__(self, result):
        self.result = result

    def research(self, question, sources=None):
        return self.result


class FakeReviewer:
    def __init__(self, status="PASS"):
        self.status = status

    def review(self, *, plan, records, research):
        return ReviewResult(status=self.status, findings=[])

    def review_proposal(self, proposal):
        return ReviewResult(
            status=self.status,
            findings=[],
            evidence=[{"proposal_id": proposal.proposal_id}],
        )


class FakeVerifier:
    def __init__(self, status="PASS"):
        self.status = status

    def verify(self, *, task_id, plan, records, audit_events):
        return VerificationResult(status=self.status, findings=[])


class OrchestratorTests(unittest.TestCase):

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
        self.memory = TaskMemory(Path(self.temp.name) / "memory.sqlite3")

    def make_orchestrator(
        self,
        plan=None,
        *,
        planner_error=None,
        researcher=None,
        reviewer_status="PASS",
        verifier_status="PASS",
        config=None,
    ):
        return MultiAgentOrchestrator(
            runtime=self.runtime,
            planner=FakePlanner(plan, planner_error),
            researcher=researcher,
            reviewer=FakeReviewer(reviewer_status),
            verifier=FakeVerifier(verifier_status),
            memory=self.memory,
            config=config or OrchestratorConfig(max_retries=0),
            research_root=Path(self.temp.name),
        )

    @staticmethod
    def analysis_plan(*step_ids):
        return Plan(
            goal="Tujuan uji",
            steps=tuple(
                PlanStep(id=step_id, description="Analisis " + step_id)
                for step_id in step_ids
            ),
        )

    def test_analysis_only_task_completes(self):
        orchestrator = self.make_orchestrator(
            self.analysis_plan("s1", "s2")
        )

        result = orchestrator.submit("Tujuan uji")

        self.assertEqual(result.status, "completed")
        self.assertEqual(result.review_status, "PASS")
        self.assertEqual(result.verification_status, "PASS")
        self.assertEqual(result.completed_steps, 2)
        self.assertEqual(
            self.runtime.tasks.get_task(result.task_id).status,
            TaskStatus.COMPLETED,
        )

        events = self.runtime.audit.read_events()
        self.assertTrue(
            any(e["event"] == "orchestrator_task_completed" for e in events)
        )
        self.assertTrue(any(e["event"] == "agent_invoked" for e in events))

    def test_read_tool_executes_through_registry(self):
        plan = Plan(
            goal="Baca",
            steps=(
                PlanStep(
                    id="s1",
                    description="Baca",
                    tool="read_file",
                    arguments={"path": "/tmp/a.txt"},
                ),
            ),
        )
        orchestrator = self.make_orchestrator(plan)

        result = orchestrator.submit("Baca file")

        self.assertEqual(result.status, "completed")
        self.read_handler.assert_called_once_with(path="/tmp/a.txt")
        self.assertEqual(result.completed_steps, 1)

    def test_write_waits_for_approval_and_rejection_never_executes(self):
        plan = Plan(
            goal="Tulis",
            steps=(
                PlanStep(
                    id="s1",
                    description="Tulis",
                    tool="write_file",
                    arguments={"path": "a.txt", "content": "Halo"},
                ),
            ),
        )
        orchestrator = self.make_orchestrator(plan)

        pending = orchestrator.submit("Tulis file")

        self.assertEqual(pending.status, "waiting_approval")
        self.assertIsNotNone(pending.approval_id)
        self.assertEqual(
            self.runtime.tasks.get_task(pending.task_id).status,
            TaskStatus.WAITING_APPROVAL,
        )
        self.write_handler.assert_not_called()

        rejected = orchestrator.reject(pending.approval_id)

        self.assertEqual(rejected.status, "failed")
        self.assertEqual(rejected.error_type, "approval_rejected")
        self.write_handler.assert_not_called()
        self.assertEqual(
            self.runtime.tasks.get_task(pending.task_id).status,
            TaskStatus.FAILED,
        )

    def test_approval_runs_tool_once_and_completes(self):
        plan = Plan(
            goal="Tulis",
            steps=(
                PlanStep(
                    id="s1",
                    description="Tulis",
                    tool="write_file",
                    arguments={"path": "a.txt", "content": "Halo"},
                ),
            ),
        )
        orchestrator = self.make_orchestrator(plan)

        pending = orchestrator.submit("Tulis file")
        completed = orchestrator.approve(pending.approval_id)

        self.assertEqual(completed.status, "completed")
        self.write_handler.assert_called_once_with(
            path="a.txt",
            content="Halo",
        )
        self.assertEqual(completed.review_status, "PASS")
        self.assertEqual(completed.verification_status, "PASS")

    def test_duplicate_approval_is_rejected(self):
        plan = Plan(
            goal="Tulis",
            steps=(
                PlanStep(
                    id="s1",
                    description="Tulis",
                    tool="write_file",
                    arguments={"path": "a.txt", "content": "Halo"},
                ),
            ),
        )
        orchestrator = self.make_orchestrator(plan)
        pending = orchestrator.submit("Tulis file")

        orchestrator.approve(pending.approval_id)

        with self.assertRaises(OrchestratorError):
            orchestrator.approve(pending.approval_id)

        self.assertEqual(self.write_handler.call_count, 1)

    def test_cancel_waiting_task_does_not_execute(self):
        plan = Plan(
            goal="Tulis",
            steps=(
                PlanStep(
                    id="s1",
                    description="Tulis",
                    tool="write_file",
                    arguments={"path": "a.txt", "content": "Halo"},
                ),
            ),
        )
        orchestrator = self.make_orchestrator(plan)
        pending = orchestrator.submit("Tulis file")
        record = orchestrator.get_task(pending.task_id)
        self.assertIsNotNone(record.pending_proposal)

        self.assertTrue(orchestrator.cancel(pending.task_id))

        self.assertIsNone(record.pending_proposal)
        self.write_handler.assert_not_called()
        self.assertEqual(
            orchestrator.get_task(pending.task_id).status,
            "cancelled",
        )
        self.assertEqual(
            self.runtime.tasks.get_task(pending.task_id).status,
            TaskStatus.CANCELLED,
        )

    def test_planner_failure_fails_task(self):
        orchestrator = self.make_orchestrator(
            planner_error=PlanError("rusak")
        )

        result = orchestrator.submit("Tujuan")

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_type, "invalid_output")
        self.assertEqual(
            self.runtime.tasks.get_task(result.task_id).status,
            TaskStatus.FAILED,
        )

    def test_provider_timeout_is_classified(self):
        orchestrator = self.make_orchestrator(
            planner_error=ProviderError("Request timeout.")
        )

        result = orchestrator.submit("Tujuan")

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_type, "provider_timeout")

    def test_iteration_limit_is_enforced(self):
        orchestrator = self.make_orchestrator(
            self.analysis_plan("s1", "s2"),
            config=OrchestratorConfig(
                max_iterations=1,
                max_retries=0,
            ),
        )

        result = orchestrator.submit("Tujuan")

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_type, "iteration_limit")
        self.assertEqual(result.completed_steps, 1)

    def test_dependencies_are_ordered_correctly(self):
        plan = Plan(
            goal="Urutan",
            steps=(
                PlanStep(
                    id="s2",
                    description="Kedua",
                    depends_on=("s1",),
                ),
                PlanStep(id="s1", description="Pertama"),
            ),
        )
        orchestrator = self.make_orchestrator(plan)

        result = orchestrator.submit("Urutan")

        record = orchestrator.get_task(result.task_id)
        self.assertEqual(
            [item.step_id for item in record.records],
            ["s1", "s2"],
        )

    def test_reviewer_failure_fails_task(self):
        orchestrator = self.make_orchestrator(
            self.analysis_plan("s1"),
            reviewer_status="FAIL",
        )

        result = orchestrator.submit("Tujuan")

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_type, "review_failed")

    def test_verifier_failure_fails_task(self):
        orchestrator = self.make_orchestrator(
            self.analysis_plan("s1"),
            verifier_status="FAIL",
        )

        result = orchestrator.submit("Tujuan")

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_type, "verification_failed")

    def test_required_research_failure_fails_task(self):
        plan = Plan(
            goal="Riset",
            steps=(
                PlanStep(
                    id="s1",
                    description="Riset",
                    requires_research=True,
                ),
            ),
        )
        researcher = FakeResearcher(
            ResearchResult(status="NOT_RUN", error="tidak ada sumber")
        )
        orchestrator = self.make_orchestrator(
            plan,
            researcher=researcher,
        )

        result = orchestrator.submit("Riset")

        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error_type, "research_failed")

    def test_memory_is_isolated_per_task(self):
        orchestrator = self.make_orchestrator(self.analysis_plan("s1"))

        first = orchestrator.submit("Tujuan satu")
        second = orchestrator.submit("Tujuan dua")

        self.assertIsNotNone(
            self.memory.recall(first.task_id, "step:s1")
        )
        self.assertIsNotNone(
            self.memory.recall(second.task_id, "step:s1")
        )
        self.assertIsNone(
            self.memory.recall("task-tidak-ada", "step:s1")
        )

    def test_cancel_completed_task_returns_false(self):
        orchestrator = self.make_orchestrator(self.analysis_plan("s1"))
        result = orchestrator.submit("Tujuan")

        self.assertFalse(orchestrator.cancel(result.task_id))

    def test_invalid_max_active_agents_is_rejected(self):
        with self.assertRaises(ValueError):
            OrchestratorConfig(max_active_agents=2)

    def test_timeout_helper(self):
        with self.assertRaises(AgentTimeoutError):
            _run_with_timeout(lambda: time.sleep(0.2), 0.01)

    def test_dependency_cycle_is_detected_as_deadlock(self):
        plan = Plan(
            goal="Siklus",
            steps=(
                PlanStep(id="s1", description="Satu", depends_on=("s2",)),
                PlanStep(id="s2", description="Dua", depends_on=("s1",)),
            ),
        )

        with self.assertRaises(PlanError):
            MultiAgentOrchestrator._order_steps(plan)


if __name__ == "__main__":
    unittest.main()
