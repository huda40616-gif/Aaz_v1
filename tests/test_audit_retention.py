"""Tes retensi audit F11: rotasi bernomor, manifest, dan batas total."""

import json
import stat
import tempfile
import unittest
from pathlib import Path

from security.audit import AuditLogger, AuditRetentionError


class AuditRetentionTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "audit.jsonl"

    def test_retention_manifest_is_written(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=2)
        audit.record("test_event", details={"marker": "synthetic"})
        manifest_path = audit.retention_manifest_path

        self.assertTrue(manifest_path.exists())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        self.assertEqual(manifest["policy"]["max_bytes_per_file"], 4096)
        self.assertEqual(manifest["format"], "agentic-ai-audit-retention-v2")
        self.assertEqual(manifest["policy"]["max_archived_segments"], 2)
        self.assertEqual(manifest["policy"]["max_total_bytes"], 4096 * 3)
        self.assertEqual(manifest["policy"]["purge"], "disabled")

    def test_existing_retention_state_with_deleted_all_segments_fails_closed(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=2)
        audit.record("test_event", details={"marker": "synthetic"})
        self.path.unlink()

        with self.assertRaisesRegex(RuntimeError, "refusing to reset"):
            AuditLogger(self.path, max_bytes=4096, backup_count=2)

    def test_rotation_keeps_immutable_segments(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=5)

        for index in range(15):
            audit.record(
                "test_event",
                details={"index": index, "note": "A" * 100},
            )

        files = [self.path, *sorted(self.path.parent.glob(
            self.path.name + ".segment.*"
        ))]

        for file in files:
            self.assertTrue(file.exists())
            self.assertLessEqual(file.stat().st_size, 4096)

        self.assertGreaterEqual(len(files), 2)
        self.assertTrue(audit.verify_chain()["ok"])

    def test_include_rotated_returns_ordered_events(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=20)

        for index in range(20):
            audit.record("test_event", details={"index": index})

        events = audit.read_events(include_rotated=True)
        indices = [
            item["details"]["index"]
            for item in events
            if item["event"] == "test_event"
        ]

        self.assertEqual(indices, sorted(indices))
        self.assertEqual(indices, list(range(20)))
        self.assertEqual(audit.read_events(), events)

    def test_rotation_does_not_lose_most_recent_event(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=20)

        for index in range(20):
            audit.record("test_event", details={"index": index})

        events = audit.read_events(include_rotated=True)
        indices = [
            item["details"]["index"]
            for item in events
            if item["event"] == "test_event"
        ]

        self.assertEqual(indices[-1], 19)

    def test_capacity_exhaustion_fails_closed_without_purging(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=1)
        stopped_at = None

        for index in range(1000):
            try:
                audit.record(
                    "test_event",
                    details={"index": index, "note": "A" * 100},
                )
            except AuditRetentionError:
                stopped_at = index
                break

        self.assertIsNotNone(stopped_at)
        before = audit.read_events()
        segment_paths = [
            self.path,
            *self.path.parent.glob(self.path.name + ".segment.*"),
        ]
        self.assertLessEqual(len(segment_paths), 2)
        self.assertEqual(before[-1]["details"]["index"], stopped_at - 1)
        self.assertTrue(audit.verify_chain()["ok"])

    def test_missing_segment_is_detected(self):
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=20)
        for index in range(20):
            audit.record(
                "test_event",
                details={"index": index, "note": "A" * 100},
            )

        archived = sorted(self.path.parent.glob(self.path.name + ".segment.*"))
        self.assertGreaterEqual(len(archived), 2)
        archived[0].unlink()

        result = audit.verify_chain()
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "MISSING")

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
        audit = AuditLogger(self.path, max_bytes=4096, backup_count=20)

        for _ in range(20):
            audit.record(
                "test_event",
                details={
                    "api_key": "nilai-sangat-rahasia",
                    "note": "api_key=abcdef123456",
                },
            )

        candidates = [
            self.path,
            *self.path.parent.glob(self.path.name + ".segment.*"),
        ]
        for candidate in candidates:
            if not candidate.exists():
                continue
            text = candidate.read_text(encoding="utf-8")
            self.assertNotIn("nilai-sangat-rahasia", text)
            self.assertNotIn("abcdef123456", text)


if __name__ == "__main__":
    unittest.main()
