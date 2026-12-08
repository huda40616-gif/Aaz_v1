"""Integrasi Writer CREATE-only dengan default ToolRegistry/AgentRuntime."""

import json
import tempfile
import unittest
from pathlib import Path

from runtime.agent_runtime import AgentRuntime, AgentRuntimeError
from runtime.persistence import PersistenceStore
from runtime.tool_registry import ToolError, create_default_registry
from security.audit import AuditLogger


class WriterRegistryIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "workspace"
        self.root.mkdir()

    def make_registry(self):
        audit = AuditLogger(Path(self.temp.name) / "audit.jsonl")
        return create_default_registry(self.root, audit=audit)

    def test_default_registry_exposes_only_writer_for_file_creation(self):
        registry = self.make_registry()

        self.assertEqual(
            registry.list_tools(),
            ["list_directory", "read_file", "write_file"],
        )

    def test_writer_requires_runtime_task_id_and_binds_one_target(self):
        registry = self.make_registry()

        # A registry obtained outside Runtime has no execution capability.
        with self.assertRaises(ToolError):
            registry.call(
                "write_file",
                task_id="task-001",
                approval_id="synthetic-approval-001",
                path="first.txt",
                content="synthetic content",
            )
        self.assertFalse((self.root / "first.txt").exists())

        runtime = AgentRuntime(
            audit_path=Path(self.temp.name) / "runtime-audit.jsonl",
            workspace=self.root,
        )
        prepared = runtime.prepare(
            "Create synthetic file",
            "write_file",
            {"path": "first.txt", "content": "synthetic content"},
        )
        runtime.approve(prepared["approval_id"])

        with self.assertRaises(AgentRuntimeError):
            runtime.execute(
                prepared["task_id"],
                "write_file",
                {"path": "second.txt", "content": "different target"},
                approval_id=prepared["approval_id"],
            )
        self.assertFalse((self.root / "second.txt").exists())

        result = runtime.execute_prepared(
            prepared["task_id"],
            approval_id=prepared["approval_id"],
        )

        self.assertEqual(result["target_id"], prepared["task_id"])
        self.assertEqual(result["path"], "first.txt")
        self.assertEqual(
            (self.root / "first.txt").read_text(encoding="utf-8"),
            "synthetic content",
        )

    def test_runtime_passes_task_id_and_audits_without_file_content(self):
        audit_path = Path(self.temp.name) / "audit.jsonl"
        runtime = AgentRuntime(
            audit_path=audit_path,
            workspace=self.root,
        )
        raw = json.dumps({
            "tool": "write_file",
            "arguments": {
                "path": "created.txt",
                "content": "synthetic-content-marker",
            },
        })

        prepared = runtime.prepare_from_json("Create synthetic file", raw)
        self.assertEqual(prepared["status"], "waiting_approval")
        runtime.approve(prepared["approval_id"])
        receipt = runtime.execute_prepared(
            prepared["task_id"],
            approval_id=prepared["approval_id"],
        )

        self.assertEqual(receipt["target_id"], prepared["task_id"])
        self.assertEqual(receipt["path"], "created.txt")
        self.assertEqual(
            (self.root / "created.txt").read_text(encoding="utf-8"),
            "synthetic-content-marker",
        )

        events = runtime.audit.read_events()
        writer_event = next(
            event for event in events
            if event["event"] == "writer_file_created"
        )
        self.assertEqual(writer_event["task_id"], prepared["task_id"])
        self.assertEqual(
            writer_event["details"]["target_id"],
            prepared["task_id"],
        )
        self.assertEqual(
            writer_event["approval_id"],
            prepared["approval_id"],
        )
        self.assertEqual(writer_event["agent_id"], "writer_service")
        self.assertNotEqual(writer_event["evidence_id"], "NOT_APPLICABLE")
        self.assertEqual(writer_event["gate_id"], "NOT_APPLICABLE")
        self.assertNotIn(
            "synthetic-content-marker",
            audit_path.read_text(encoding="utf-8"),
        )
        self.assertTrue(runtime.audit.verify_chain()["ok"])

    def test_registry_cannot_execute_even_with_forged_ids(self):
        runtime = AgentRuntime(
            audit_path=Path(self.temp.name) / "runtime-audit.jsonl",
            workspace=self.root,
        )
        prepared = runtime.prepare(
            "Create through runtime",
            "write_file",
            {"path": "guarded.txt", "content": "synthetic"},
        )
        runtime.approve(prepared["approval_id"])

        with self.assertRaises(ToolError):
            runtime._registry.call(
                "write_file",
                task_id=prepared["task_id"],
                approval_id=prepared["approval_id"],
                path="guarded.txt",
                content="synthetic",
            )
        self.assertFalse((self.root / "guarded.txt").exists())

        runtime.execute_prepared(
            prepared["task_id"],
            approval_id=prepared["approval_id"],
        )
        self.assertEqual(
            (self.root / "guarded.txt").read_text(encoding="utf-8"),
            "synthetic",
        )

    def test_existing_file_is_not_overwritten_through_runtime(self):
        target = self.root / "existing.txt"
        target.write_text("original", encoding="utf-8")
        runtime = AgentRuntime(
            audit_path=Path(self.temp.name) / "existing-audit.jsonl",
            workspace=self.root,
        )
        prepared = runtime.prepare(
            "Replace existing file",
            "write_file",
            {"path": "existing.txt", "content": "replacement"},
        )
        runtime.approve(prepared["approval_id"])

        with self.assertRaises(ToolError):
            runtime.execute_prepared(
                prepared["task_id"],
                approval_id=prepared["approval_id"],
            )

        self.assertEqual(target.read_text(encoding="utf-8"), "original")

    def test_completed_writer_task_cannot_be_replayed_after_runtime_restart(self):
        database = Path(self.temp.name) / "runtime.sqlite3"
        audit_path = Path(self.temp.name) / "runtime-audit.jsonl"
        store = PersistenceStore(database)
        first = AgentRuntime(
            audit_path=audit_path,
            workspace=self.root,
            store=store,
        )
        raw = json.dumps({
            "tool": "write_file",
            "arguments": {
                "path": "once.txt",
                "content": "write-once",
            },
        })

        prepared = first.prepare_from_json("Create once", raw)
        first.approve(prepared["approval_id"])
        first.execute_prepared(
            prepared["task_id"],
            approval_id=prepared["approval_id"],
        )

        second = AgentRuntime(
            audit_path=audit_path,
            workspace=self.root,
            store=store,
        )
        with self.assertRaises(AgentRuntimeError):
            second.execute_prepared(
                prepared["task_id"],
                approval_id=prepared["approval_id"],
            )

        self.assertEqual(
            (self.root / "once.txt").read_text(encoding="utf-8"),
            "write-once",
        )


if __name__ == "__main__":
    unittest.main()
