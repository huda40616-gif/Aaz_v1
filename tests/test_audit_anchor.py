"""Tes payload checkpoint audit dengan event sintetis."""

import base64
import tempfile
import unittest
from pathlib import Path

from security.audit import AuditLogger
from security.audit_anchor import (
    ANCHOR_FIELDS,
    anchor_payload_sha256,
    build_anchor_payload,
    build_anchor_payload_from_files,
    canonical_anchor_bytes,
    read_audit_segments_readonly,
    validate_anchor_payload,
    verify_events_against_signed_anchors,
    verify_signed_anchor_chain,
)


class AuditAnchorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.audit = AuditLogger(Path(self.temp.name) / "synthetic-audit.jsonl")
        self.audit.record("synthetic_started", task_id="task-synthetic")
        self.audit.record(
            "synthetic_completed",
            task_id="task-synthetic",
            target_id="target-synthetic",
        )
        self.audit_path = self.audit.log_path

    def test_builds_minimal_owner_signing_payload(self):
        payload = build_anchor_payload(
            self.audit.read_events(),
            log_id="synthetic-log",
            generated_at="2026-12-05T00:00:00+00:00",
        )

        self.assertEqual(set(payload), ANCHOR_FIELDS)
        self.assertEqual(payload["event_count"], 2)
        self.assertEqual(payload["anchor_sequence"], 0)
        self.assertEqual(payload["last_sequence"], 1)
        self.assertEqual(
            payload["entry_hash"],
            self.audit.read_events()[-1]["entry_hash"],
        )
        self.assertTrue(canonical_anchor_bytes(payload))
        self.assertEqual(len(anchor_payload_sha256(payload)), 64)

    def test_tampered_chain_cannot_be_anchored(self):
        events = self.audit.read_events()
        events[0]["details"]["tampered"] = True

        with self.assertRaisesRegex(ValueError, "anchor tidak dibuat"):
            build_anchor_payload(events, log_id="synthetic-log")

    def test_incomplete_prefix_cannot_be_anchored(self):
        events = self.audit.read_events()
        del events[0]

        with self.assertRaisesRegex(ValueError, "anchor tidak dibuat"):
            build_anchor_payload(events, log_id="synthetic-log")

    def test_invalid_log_id_or_previous_anchor_is_rejected(self):
        events = self.audit.read_events()
        with self.assertRaises(ValueError):
            build_anchor_payload(events, log_id="../outside")
        with self.assertRaises(ValueError):
            build_anchor_payload(
                events,
                log_id="synthetic-log",
                previous_anchor_hash="not-a-hash",
            )

    def test_payload_schema_rejects_unexpected_fields(self):
        payload = build_anchor_payload(
            self.audit.read_events(),
            log_id="synthetic-log",
        )
        payload["private_key"] = "must-not-be-present"

        with self.assertRaisesRegex(ValueError, "Schema anchor"):
            validate_anchor_payload(payload)

    def test_signed_anchor_chain_without_trust_backend_is_unverifiable(self):
        payload = build_anchor_payload(
            self.audit.read_events(),
            log_id="synthetic-log",
        )
        envelope = {
            "payload": payload,
            "signature": base64.b64encode(b"synthetic-signature").decode("ascii"),
            "signer_fingerprint": "synthetic-fingerprint",
        }

        result = verify_signed_anchor_chain(
            [envelope],
            trusted_fingerprint=None,
            signature_verifier=None,
        )

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "UNVERIFIABLE")

    def test_signed_anchor_chain_uses_pinned_external_verifier(self):
        # This callback is a synthetic interface stub, not cryptographic evidence.
        first = build_anchor_payload(
            self.audit.read_events(),
            log_id="synthetic-log",
        )
        self.audit.record("synthetic_next", task_id="task-synthetic")
        second = build_anchor_payload(
            self.audit.read_events(),
            log_id="synthetic-log",
            anchor_sequence=1,
            previous_anchor_hash=anchor_payload_sha256(first),
        )
        envelopes = [
            {
                "payload": payload,
                "signature": base64.b64encode(b"synthetic-signature").decode("ascii"),
                "signer_fingerprint": "pinned-test-fingerprint",
            }
            for payload in (first, second)
        ]

        result = verify_signed_anchor_chain(
            envelopes,
            trusted_fingerprint="pinned-test-fingerprint",
            signature_verifier=lambda _payload, _signature, _fingerprint: True,
        )

        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "VALID")

    def test_signed_anchor_detects_missing_or_unanchored_events(self):
        events = self.audit.read_events()
        payload = build_anchor_payload(events, log_id="synthetic-log")
        envelope = {
            "payload": payload,
            "signature": base64.b64encode(b"synthetic-signature").decode("ascii"),
            "signer_fingerprint": "pinned-test-fingerprint",
        }
        verifier = lambda _payload, _signature, _fingerprint: True

        missing = verify_events_against_signed_anchors(
            events[:-1],
            [envelope],
            trusted_fingerprint="pinned-test-fingerprint",
            signature_verifier=verifier,
        )
        self.assertEqual(missing["status"], "MISSING")

        self.audit.record("synthetic_suffix", task_id="task-synthetic")
        unanchored = verify_events_against_signed_anchors(
            self.audit.read_events(),
            [envelope],
            trusted_fingerprint="pinned-test-fingerprint",
            signature_verifier=verifier,
        )
        self.assertEqual(unanchored["status"], "INCOMPLETE")

    def test_signed_anchor_chain_detects_missing_predecessor_and_replacement(self):
        events = self.audit.read_events()
        first = build_anchor_payload(events, log_id="synthetic-log")
        self.audit.record("synthetic_next", task_id="task-synthetic")
        second = build_anchor_payload(
            self.audit.read_events(),
            log_id="synthetic-log",
            anchor_sequence=1,
            previous_anchor_hash=anchor_payload_sha256(first),
        )
        envelope = lambda payload: {
            "payload": payload,
            "signature": base64.b64encode(b"synthetic-signature").decode("ascii"),
            "signer_fingerprint": "pinned-test-fingerprint",
        }
        verifier = lambda _payload, _signature, _fingerprint: True

        missing = verify_signed_anchor_chain(
            [envelope(second)],
            trusted_fingerprint="pinned-test-fingerprint",
            signature_verifier=verifier,
        )
        self.assertEqual(missing["status"], "MISSING")

        replaced = dict(second)
        replaced["previous_anchor_hash"] = "f" * 64
        replaced_envelope = envelope(replaced)
        replaced_result = verify_signed_anchor_chain(
            [envelope(first), replaced_envelope],
            trusted_fingerprint="pinned-test-fingerprint",
            signature_verifier=verifier,
        )
        self.assertEqual(replaced_result["status"], "TAMPERED")

    def test_readonly_segment_loader_and_file_anchor(self):
        before = self.audit_path.read_bytes()
        events = read_audit_segments_readonly(
            [self.audit_path.name],
            allowed_root=self.temp.name,
        )
        payload = build_anchor_payload_from_files(
            [self.audit_path.name],
            allowed_root=self.temp.name,
            log_id="synthetic-log",
            generated_at="2026-12-06T00:00:00+00:00",
        )

        self.assertEqual(len(events), 2)
        self.assertEqual(payload["event_count"], 2)
        self.assertNotIn("details", payload)
        self.assertEqual(before, self.audit_path.read_bytes())

    def test_readonly_segment_loader_rejects_outside_path(self):
        outside = Path(self.temp.name).parent / "outside-audit.jsonl"

        with self.assertRaises(ValueError):
            read_audit_segments_readonly(
                [outside],
                allowed_root=self.temp.name,
            )

    def test_readonly_segment_loader_rejects_symlink(self):
        link = Path(self.temp.name) / "linked-audit.jsonl"
        try:
            link.symlink_to(self.audit_path)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink tidak tersedia pada filesystem ini.")

        with self.assertRaises(ValueError):
            read_audit_segments_readonly(
                [link],
                allowed_root=self.temp.name,
            )


if __name__ == "__main__":
    unittest.main()
