"""Tes Writer CREATE-only, atomic no-overwrite, dan Target ID Lock."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from agents.writer import Writer, WriterError
from security.audit import AuditLogger


class FailingAudit:
    def __init__(self, fail_on):
        self.fail_on = fail_on
        self.events = []

    def record(self, event, **kwargs):
        self.events.append(event)
        if event == self.fail_on:
            raise OSError("synthetic audit failure")


class WriterTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "workspace"
        self.root.mkdir()
        self.audit_path = Path(self.temp.name) / "audit.jsonl"
        self.audit = AuditLogger(self.audit_path)
        self.writer = Writer(self.root, audit=self.audit)

    def test_create_writes_new_file_and_receipt(self):
        receipt = self.writer.create("t-1", "catatan.txt", "isi aman")

        target = self.root / "catatan.txt"
        self.assertEqual(target.read_text(encoding="utf-8"), "isi aman")
        self.assertEqual(receipt.target_id, "t-1")
        self.assertEqual(receipt.relative_path, "catatan.txt")
        self.assertEqual(receipt.bytes_written, len("isi aman".encode()))
        self.assertEqual(
            receipt.sha256,
            hashlib.sha256("isi aman".encode()).hexdigest(),
        )

    def test_existing_file_is_never_overwritten(self):
        target = self.root / "catatan.txt"
        target.write_text("asli", encoding="utf-8")

        with self.assertRaises(WriterError):
            self.writer.create("t-1", "catatan.txt", "pengganti")

        self.assertEqual(target.read_text(encoding="utf-8"), "asli")

    def test_target_substitution_is_rejected(self):
        self.writer.create("t-1", "a.txt", "isi a")

        with self.assertRaises(WriterError):
            self.writer.create("t-1", "b.txt", "isi b")

        self.assertFalse((self.root / "b.txt").exists())

    def test_path_traversal_is_rejected(self):
        with self.assertRaises(WriterError):
            self.writer.create("t-1", "../keluar.txt", "isi")

        self.assertFalse((Path(self.temp.name) / "keluar.txt").exists())

    def test_empty_or_whitespace_content_is_rejected(self):
        for content in ("", "   ", "\n\t"):
            with self.assertRaises(WriterError):
                self.writer.create("t-1", "kosong.txt", content)

        self.assertFalse((self.root / "kosong.txt").exists())

    def test_audit_does_not_contain_file_content(self):
        self.writer.create("t-1", "rahasia.txt", "ISI-SANGAT-RAHASIA")

        text = self.audit_path.read_text(encoding="utf-8")
        self.assertIn("writer_file_created", text)
        self.assertNotIn("ISI-SANGAT-RAHASIA", text)

        event = [
            item
            for item in self.audit.read_events()
            if item["event"] == "writer_file_created"
        ][-1]
        self.assertEqual(event["details"]["target_id"], "t-1")
        self.assertEqual(event["details"]["bytes_written"], 18)
        self.assertTrue(self.audit.verify_chain()["ok"])

    def test_lock_is_released_after_success_and_failure(self):
        self.writer.create("t-1", "a.txt", "isi a")
        self.assertFalse(self.writer.locks.is_locked)

        with self.assertRaises(WriterError):
            self.writer.create("t-2", "a.txt", "isi lain")

        self.assertFalse(self.writer.locks.is_locked)

    def test_writer_requires_audit(self):
        with self.assertRaises(WriterError):
            Writer(self.root)

    def test_failed_intent_audit_prevents_file_creation(self):
        audit = FailingAudit("writer_file_create_intent")
        writer = Writer(self.root, audit=audit)

        with self.assertRaises(WriterError):
            writer.create("task-intent-failure", "never.txt", "synthetic")

        self.assertFalse((self.root / "never.txt").exists())

    def test_failed_completion_audit_reports_file_was_created(self):
        audit = FailingAudit("writer_file_created")
        writer = Writer(self.root, audit=audit)

        with self.assertRaisesRegex(WriterError, "File sudah dibuat"):
            writer.create("task-completion-failure", "created.txt", "synthetic")

        self.assertEqual(
            (self.root / "created.txt").read_text(encoding="utf-8"),
            "synthetic",
        )
        self.assertEqual(
            audit.events,
            ["writer_file_create_intent", "writer_file_created"],
        )


if __name__ == "__main__":
    unittest.main()
