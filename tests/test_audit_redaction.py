"""Tes redaksi dan batas ukuran audit log F10."""

import tempfile
import unittest
from pathlib import Path

from security.audit import AuditLogger, MAX_DETAILS_BYTES


class AuditRedactionTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "audit.jsonl"
        self.audit = AuditLogger(self.path)

    def test_secret_and_sensitive_keys_are_redacted(self):
        self.audit.record(
            "test_event",
            details={
                "api_key": "nilai-rahasia",
                "password": "hunter2",
                "prompt": "instruksi rahasia",
                "content": "isi file",
                "safe": "terlihat",
            },
        )

        text = self.path.read_text(encoding="utf-8")

        self.assertNotIn("nilai-rahasia", text)
        self.assertNotIn("hunter2", text)
        self.assertNotIn("instruksi rahasia", text)
        self.assertNotIn("isi file", text)
        self.assertIn("[REDACTED]", text)
        self.assertIn("terlihat", text)

    def test_credential_pattern_is_redacted_inside_string(self):
        self.audit.record(
            "test_event",
            details={"note": "api_key=abcdef123456"},
        )

        text = self.path.read_text(encoding="utf-8")
        self.assertNotIn("abcdef123456", text)
        self.assertIn("[REDACTED]", text)

    def test_oversized_details_are_replaced_with_marker(self):
        self.audit.record(
            "test_event",
            details={
                f"field_{index}": "A" * 500
                for index in range(50)
            },
        )

        event = self.audit.read_events()[0]
        self.assertTrue(event["details"].get("truncated"))
        self.assertGreater(
            event["details"]["original_bytes"],
            MAX_DETAILS_BYTES,
        )

    def test_log_is_rotated_when_max_bytes_exceeded(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=5)

        for index in range(20):
            audit.record(
                "test_event",
                details={"index": index, "note": "A" * 100},
            )

        rotated = list(self.path.parent.glob(self.path.name + ".segment.*"))
        self.assertTrue(rotated)
        self.assertFalse(self.path.with_name(self.path.name + ".1").exists())
        self.assertLessEqual(self.path.stat().st_size, 4096)
        self.assertTrue(
            all(item.stat().st_size <= 4096 for item in rotated)
        )
        events = audit.read_events(include_rotated=True)
        self.assertEqual(
            sum(event.get("event") == "test_event" for event in events),
            20,
        )
        self.assertTrue(audit.verify_chain(events)["ok"])

    def test_invalid_max_bytes_is_rejected(self):
        with self.assertRaises(ValueError):
            AuditLogger(self.path, max_bytes=10)

    def test_invalid_audit_line_does_not_break_read(self):
        self.audit.record("valid_event")
        with self.path.open("a", encoding="utf-8") as file:
            file.write("{bukan json\n")

        events = self.audit.read_events()

        self.assertEqual(events[-1]["event"], "audit_line_invalid")


if __name__ == "__main__":
    unittest.main()
