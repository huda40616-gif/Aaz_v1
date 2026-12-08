"""Tes Verifier read-only terhadap integritas hash chain audit."""

import json
import tempfile
import unittest
from pathlib import Path

from agents.models import ExecutionRecord, Plan, PlanStep
from agents.verifier import Verifier
from security.audit import AuditLogger


class VerifierHashChainTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "audit.jsonl"
        self.audit = AuditLogger(self.path)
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
        self.record = ExecutionRecord(
            step_id="s1",
            status="completed",
            tool="read_file",
            subtask_id="sub-1",
        )
        self.audit.record("orchestrator_task_started", task_id="task-1")
        self.audit.record("tool_execution_completed", task_id="sub-1")

    def test_valid_local_chain_is_inconclusive_without_trusted_anchor(self):
        result = self.verifier.verify(
            task_id="task-1",
            plan=self.plan,
            records=[self.record],
            audit_events=self.audit.read_events(),
        )

        self.assertEqual(result.status, "INCONCLUSIVE")
        self.assertTrue(
            any("anchor eksternal tepercaya" in item for item in result.findings)
        )

    def test_tampered_chain_is_inconclusive_and_read_only(self):
        events = self.audit.read_events()
        events[0]["details"]["tampered"] = True
        before = json.dumps(events, sort_keys=True)

        result = self.verifier.verify(
            task_id="task-1",
            plan=self.plan,
            records=[self.record],
            audit_events=events,
        )

        self.assertEqual(result.status, "INCONCLUSIVE")
        self.assertTrue(
            any("Rantai hash" in finding for finding in result.findings)
        )
        self.assertEqual(before, json.dumps(events, sort_keys=True))

    def test_missing_hashes_are_inconclusive(self):
        events = self.audit.read_events()
        for event in events:
            event.pop("hash", None)

        result = self.verifier.verify(
            task_id="task-1",
            plan=self.plan,
            records=[self.record],
            audit_events=events,
        )

        self.assertEqual(result.status, "INCONCLUSIVE")
        self.assertTrue(
            any("hash audit hilang" in finding for finding in result.findings)
        )

    def test_malformed_event_shape_is_inconclusive(self):
        result = self.verifier.verify(
            task_id="task-1",
            plan=self.plan,
            records=[self.record],
            audit_events=[None],
        )

        self.assertEqual(result.status, "INCONCLUSIVE")


if __name__ == "__main__":
    unittest.main()
