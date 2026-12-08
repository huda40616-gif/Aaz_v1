"""Tes keamanan dan independensi peran Multi-Agent F9."""

import tempfile
import unittest
from pathlib import Path

from agents.executor import Executor
from agents.models import ExecutionRecord, Plan, PlanStep
from agents.planner import Planner
from agents.researcher import Researcher
from agents.reviewer import Reviewer
from agents.verifier import Verifier
from runtime.agent_runtime import AgentRuntime
from runtime.tool_registry import ToolRegistry
from security.audit import AuditLogger


class VerifierTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.audit_path = Path(self.temp.name) / "audit.jsonl"
        self.audit = AuditLogger(self.audit_path)
        self.verifier = Verifier()
        self.plan = Plan(
            goal="Uji",
            steps=(
                PlanStep(
                    id="s1",
                    description="Baca",
                    tool="read_file",
                    arguments={"path": "a.txt"},
                ),
            ),
        )

    def test_local_audit_evidence_without_anchor_is_inconclusive(self):
        self.audit.record(
            "orchestrator_task_started",
            task_id="task-1",
        )
        self.audit.record(
            "tool_execution_completed",
            task_id="sub-1",
        )
        record = ExecutionRecord(
            step_id="s1",
            status="completed",
            tool="read_file",
            subtask_id="sub-1",
        )

        result = self.verifier.verify(
            task_id="task-1",
            plan=self.plan,
            records=[record],
            audit_events=self.audit.read_events(),
        )

        self.assertEqual(result.status, "INCONCLUSIVE")
        self.assertTrue(result.evidence)

    def test_missing_audit_evidence_is_inconclusive(self):
        record = ExecutionRecord(
            step_id="s1",
            status="completed",
            tool="read_file",
            subtask_id="sub-1",
        )

        result = self.verifier.verify(
            task_id="task-1",
            plan=self.plan,
            records=[record],
            audit_events=[],
        )

        self.assertEqual(result.status, "INCONCLUSIVE")

    def test_failed_record_remains_inconclusive_without_trusted_audit(self):
        self.audit.record(
            "orchestrator_task_started",
            task_id="task-1",
        )
        record = ExecutionRecord(
            step_id="s1",
            status="failed",
            tool="read_file",
            error="ToolError",
        )

        result = self.verifier.verify(
            task_id="task-1",
            plan=self.plan,
            records=[record],
            audit_events=self.audit.read_events(),
        )

        self.assertEqual(result.status, "INCONCLUSIVE")

    def test_no_records_is_not_run(self):
        result = self.verifier.verify(
            task_id="task-1",
            plan=self.plan,
            records=[],
            audit_events=[],
        )

        self.assertEqual(result.status, "NOT_RUN")

    def test_verifier_does_not_modify_audit(self):
        self.audit.record(
            "orchestrator_task_started",
            task_id="task-1",
        )
        before = self.audit_path.read_bytes()
        record = ExecutionRecord(
            step_id="s1",
            status="completed",
            tool="read_file",
            subtask_id="sub-1",
        )

        self.verifier.verify(
            task_id="task-1",
            plan=self.plan,
            records=[record],
            audit_events=self.audit.read_events(),
        )

        self.assertEqual(before, self.audit_path.read_bytes())


class RoleBoundaryTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        registry = ToolRegistry()
        registry.register("read_file", lambda path: "data")
        self.runtime = AgentRuntime(
            registry=registry,
            audit_path=Path(self.temp.name) / "audit.jsonl",
        )

    def test_verifier_has_no_execution_or_runtime_surface(self):
        verifier = Verifier()

        self.assertFalse(hasattr(verifier, "execute"))
        self.assertFalse(hasattr(verifier, "runtime"))
        self.assertFalse(hasattr(verifier, "approve"))
        self.assertFalse(hasattr(verifier, "reject"))

    def test_executor_has_no_review_or_verification_surface(self):
        executor = Executor(self.runtime)

        self.assertFalse(hasattr(executor, "review"))
        self.assertFalse(hasattr(executor, "verify"))

    def test_roles_do_not_reference_orchestrator(self):
        planner = Planner(self.runtime.llm)
        researcher = Researcher(Path(self.temp.name))
        reviewer = Reviewer()

        for role in (planner, researcher, reviewer):
            self.assertFalse(hasattr(role, "orchestrator"))

    def test_researcher_cannot_write(self):
        researcher = Researcher(Path(self.temp.name))
        self.assertFalse(hasattr(researcher, "write_file"))
        self.assertFalse(hasattr(researcher, "registry"))


if __name__ == "__main__":
    unittest.main()
