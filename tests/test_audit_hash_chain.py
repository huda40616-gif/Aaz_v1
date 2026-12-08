"""Tes hash chain audit: integritas, deteksi perubahan, dan correlation ID."""

import json
import tempfile
import unittest
from pathlib import Path

from security.audit import (
    AUDIT_CONTEXT_FIELDS,
    NOT_APPLICABLE,
    GENESIS_HASH,
    AuditLogger,
    AuditIntegrityError,
    verify_event_chain,
)


class AuditHashChainTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "audit.jsonl"
        self.audit = AuditLogger(self.path)

    def _rewrite(self, events):
        self.path.write_text(
            "".join(
                json.dumps(event, ensure_ascii=False, separators=(",", ":"))
                + "\n"
                for event in events
            ),
            encoding="utf-8",
        )

    def test_chain_is_valid_and_linked(self):
        for index in range(5):
            self.audit.record("test_event", details={"index": index})

        events = self.audit.read_events()
        self.assertEqual(events[0]["prev_hash"], GENESIS_HASH)
        self.assertEqual([event["sequence"] for event in events], list(range(5)))

        result = self.audit.verify_chain()
        self.assertTrue(result["ok"], result["findings"])
        self.assertEqual(result["status"], "VALID")
        self.assertEqual(result["external_anchor_status"], "UNVERIFIABLE")
        self.assertEqual(result["checked"], 5)

    def test_default_correlation_id_is_present(self):
        self.audit.record("test_event")

        event = self.audit.read_events()[0]
        self.assertTrue(event["correlation_id"])
        self.assertEqual(len(event["correlation_id"]), 32)
        self.assertEqual(event["hash"], event["entry_hash"])
        for field in AUDIT_CONTEXT_FIELDS:
            self.assertIn(field, event)
            self.assertTrue(event[field])
        self.assertEqual(event["task_id"], NOT_APPLICABLE)

    def test_correlation_components_are_recorded_and_redacted(self):
        self.audit.record(
            "test_event",
            correlation_id="corr-1",
            correlation={
                "task_id": "task-1",
                "target_id": "target-1",
                "api_key": "nilai-rahasia",
            },
        )

        event = self.audit.read_events()[0]
        self.assertEqual(event["correlation_id"], "corr-1")
        self.assertEqual(event["correlation"]["task_id"], "task-1")
        self.assertEqual(event["correlation"]["target_id"], "target-1")
        self.assertEqual(event["correlation"]["api_key"], "[REDACTED]")

        text = self.path.read_text(encoding="utf-8")
        self.assertNotIn("nilai-rahasia", text)

    def test_modified_event_breaks_hash(self):
        self.audit.record("test_event", details={"index": 0})
        self.audit.record("test_event", details={"index": 1})

        events = self.audit.read_events()
        events[0]["details"]["index"] = 99
        self._rewrite(events)

        result = self.audit.verify_chain()
        self.assertFalse(result["ok"])
        self.assertTrue(
            any("hash tidak cocok" in finding for finding in result["findings"])
        )

    def test_removed_middle_event_breaks_chain(self):
        for index in range(3):
            self.audit.record("test_event", details={"index": index})

        events = self.audit.read_events()
        del events[1]
        self._rewrite(events)

        result = self.audit.verify_chain()
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "MISSING")
        self.assertTrue(
            any("Sequence hilang" in finding for finding in result["findings"])
        )

    def test_removed_prefix_is_incomplete_not_a_new_genesis(self):
        for index in range(3):
            self.audit.record("test_event", details={"index": index})

        events = self.audit.read_events()
        del events[0]

        result = verify_event_chain(events)

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertTrue(
            any("Prefix audit hilang" in finding for finding in result["findings"])
        )

    def test_empty_chain_is_missing(self):
        result = verify_event_chain([])

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "MISSING")

    def test_blank_line_is_not_silently_skipped(self):
        self.audit.record("test_event")
        original = self.path.read_text(encoding="utf-8")
        self.path.write_text(original + "\n", encoding="utf-8")

        result = self.audit.verify_chain()

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "TAMPERED")

    def test_hash_alias_mismatch_breaks_chain(self):
        self.audit.record("test_event")
        event = self.audit.read_events()[0]
        event["entry_hash"] = "f" * 64

        self.assertFalse(verify_event_chain([event])["ok"])

    def test_chain_continues_after_logger_restart(self):
        self.audit.record("test_event", details={"index": 0})
        self.audit.record("test_event", details={"index": 1})

        restarted = AuditLogger(self.path)
        restarted.record("test_event", details={"index": 2})

        events = restarted.read_events()
        self.assertEqual(events[2]["sequence"], 2)
        self.assertEqual(events[2]["prev_hash"], events[1]["hash"])
        self.assertTrue(restarted.verify_chain()["ok"])

    def test_stale_logger_instance_fails_closed_after_external_append(self):
        first = AuditLogger(self.path)
        stale = AuditLogger(self.path)

        first.record("test_event", details={"writer": "first"})

        with self.assertRaises(AuditIntegrityError):
            stale.record("test_event", details={"writer": "stale"})

        self.assertEqual(len(first.read_events()), 1)

    def test_chain_survives_rotation(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=20)

        for index in range(20):
            audit.record("test_event", details={"index": index, "note": "A" * 80})

        self.assertTrue(
            list(self.path.parent.glob(self.path.name + ".segment.*"))
        )
        result = audit.verify_chain()
        self.assertTrue(result["ok"], result["findings"][:3])
        self.assertGreater(result["checked"], 0)


if __name__ == "__main__":
    unittest.main()
