"""Tes batas proses Verifier dengan input bukti sintetis."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from agents.models import ExecutionRecord, Plan, PlanStep
from agents.orchestrator import MultiAgentOrchestrator
from agents.process_verifier import ProcessVerifier
from agents.verifier_worker import _verify
from runtime.agent_runtime import AgentRuntime
from runtime.tool_registry import ToolRegistry
from security.audit import AuditLogger


class ProcessVerifierTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.audit_path = Path(self.temp.name) / "audit.jsonl"
        self.audit = AuditLogger(self.audit_path)
        self.verifier = ProcessVerifier()
        self.plan = Plan(
            goal="synthetic verification",
            steps=(
                PlanStep(
                    id="step-1",
                    description="synthetic read",
                    tool="read_file",
                    arguments={"path": "synthetic.txt"},
                ),
            ),
        )
        self.records = [
            ExecutionRecord(
                step_id="step-1",
                status="completed",
                tool="read_file",
                subtask_id="subtask-1",
            )
        ]
        self.audit.record("orchestrator_task_started", task_id="task-1")
        self.audit.record(
            "tool_execution_completed",
            task_id="subtask-1",
        )

    def test_unanchored_evidence_is_inconclusive_in_worker_process(self):
        result = self.verifier.verify(
            task_id="task-1",
            plan=self.plan,
            records=self.records,
            audit_events=self.audit.read_events(),
        )

        self.assertEqual(result.status, "INCONCLUSIVE")
        self.assertEqual(len(result.evidence), 1)

    def test_worker_pass_is_downgraded_without_os_isolation(self):
        response = json.dumps(
            {"status": "PASS", "findings": [], "evidence": []}
        ).encode("utf-8")
        with patch(
            "agents.process_verifier.subprocess.run",
            return_value=SimpleNamespace(returncode=0, stdout=response),
        ) as run:
            result = self.verifier.verify(
                task_id="task-1",
                plan=self.plan,
                records=self.records,
                audit_events=self.audit.read_events(),
            )

        self.assertEqual(result.status, "INCONCLUSIVE")
        self.assertTrue(
            any("isolasi OS-level belum dibuktikan" in item
                for item in result.findings)
        )
        self.assertEqual(run.call_args.kwargs["start_new_session"], True)
        self.assertEqual(
            set(run.call_args.kwargs["env"]),
            {
                "PYTHONPATH",
                "PYTHONIOENCODING",
                "PYTHONUTF8",
                "PYTHONDONTWRITEBYTECODE",
                "PYTHONNOUSERSITE",
            },
        )

    def test_tampered_chain_fails_closed(self):
        events = self.audit.read_events()
        events[0]["details"]["synthetic_tamper"] = True
        before = json.dumps(events, sort_keys=True)

        result = self.verifier.verify(
            task_id="task-1",
            plan=self.plan,
            records=self.records,
            audit_events=events,
        )

        self.assertEqual(result.status, "INCONCLUSIVE")
        self.assertEqual(before, json.dumps(events, sort_keys=True))

    def test_missing_hashes_fail_closed_in_worker(self):
        events = self.audit.read_events()
        for event in events:
            event.pop("hash", None)

        result = self.verifier.verify(
            task_id="task-1",
            plan=self.plan,
            records=self.records,
            audit_events=events,
        )

        self.assertEqual(result.status, "INCONCLUSIVE")

    def test_verifier_has_no_execution_or_runtime_api(self):
        self.assertFalse(hasattr(self.verifier, "runtime"))
        self.assertFalse(hasattr(self.verifier, "execute"))
        self.assertFalse(hasattr(self.verifier, "approve"))
        self.assertFalse(hasattr(self.verifier, "reject"))

    def test_worker_rejects_unknown_request_fields(self):
        result = _verify({
            "protocol_version": 1,
            "task_id": "task-1",
            "plan": None,
            "records": [],
            "audit_events": [],
            "authorization": "unexpected",
        })

        self.assertEqual(result.status, "INCONCLUSIVE")

    def test_orchestrator_uses_process_verifier_by_default(self):
        runtime = AgentRuntime(
            registry=ToolRegistry(),
            audit_path=Path(self.temp.name) / "runtime-audit.jsonl",
        )
        orchestrator = MultiAgentOrchestrator(
            runtime=runtime,
            planner=Mock(),
            researcher=Mock(),
            reviewer=Mock(),
            memory=Mock(),
            research_root=self.temp.name,
        )

        self.assertIsInstance(orchestrator.verifier, ProcessVerifier)


if __name__ == "__main__":
    unittest.main()
