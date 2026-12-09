"""Tes retensi audit F11: rotasi bernomor, manifest, dan batas total."""

import json
import stat
import tempfile
import unittest
from pathlib import Path

from security.audit import AuditLogger


TEST_TMP_ROOT = Path(__file__).resolve().parent.parent / "workspace" / "test-tmp"


class AuditRetentionTests(unittest.TestCase):

    def setUp(self):
        TEST_TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=TEST_TMP_ROOT)
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "audit.jsonl"

    def test_retention_manifest_is_written(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=2)
        manifest_path = audit.retention_manifest_path

        self.assertTrue(manifest_path.exists())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        self.assertEqual(manifest["policy"]["max_bytes_per_file"], 4096)
        self.assertEqual(manifest["policy"]["backup_count"], 2)
        self.assertEqual(manifest["policy"]["max_total_bytes"], 4096 * 3)

    def test_numbered_rotation_respects_backup_count(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=2)

        for index in range(600):
            audit.record(
                "test_event",
                details={"index": index, "note": "A" * 100},
            )

        files = [
            self.path,
            self.path.with_name(self.path.name + ".1"),
            self.path.with_name(self.path.name + ".2"),
        ]

        for file in files:
            self.assertTrue(file.exists())
            self.assertLessEqual(file.stat().st_size, 4096)

        self.assertFalse(
            self.path.with_name(self.path.name + ".3").exists()
        )

    def test_include_rotated_returns_ordered_events(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=2)

        for index in range(300):
            audit.record("test_event", details={"index": index})

        events = audit.read_events(include_rotated=True)
        indices = [
            item["details"]["index"]
            for item in events
            if item["event"] == "test_event"
        ]

        self.assertEqual(indices, sorted(indices))
        self.assertLessEqual(len(indices), 300)
        self.assertGreater(len(indices), 0)

    def test_rotation_does_not_lose_most_recent_event(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=1)

        for index in range(200):
            audit.record("test_event", details={"index": index})

        events = audit.read_events(include_rotated=True)
        indices = [
            item["details"]["index"]
            for item in events
            if item["event"] == "test_event"
        ]

        self.assertEqual(indices[-1], 199)

    def test_audit_files_are_owner_only(self):
        audit = AuditLogger(self.path)
        audit.record("test_event", details={"safe": "terlihat"})

        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(
            stat.S_IMODE(audit.retention_manifest_path.stat().st_mode),
            0o600,
        )

    def test_single_oversized_event_is_truncated_to_limit(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=1)
        audit.record(
            "test_event",
            details={
                f"field_{index}": "A" * 480 for index in range(15)
            },
        )

        self.assertLessEqual(self.path.stat().st_size, 4096)
        event = audit.read_events()[-1]
        self.assertTrue(event["details"].get("truncated"))

    def test_secret_not_present_in_any_rotated_file(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=2)

        for _ in range(120):
            audit.record(
                "test_event",
                details={
                    "api_key": "nilai-sangat-rahasia",
                    "note": "api_key=abcdef123456",
                },
            )

        for index in range(0, 3):
            candidate = (
                self.path
                if index == 0
                else self.path.with_name(self.path.name + f".{index}")
            )
            if not candidate.exists():
                continue
            text = candidate.read_text(encoding="utf-8")
            self.assertNotIn("nilai-sangat-rahasia", text)
            self.assertNotIn("abcdef123456", text)


if __name__ == "__main__":
    unittest.main()
