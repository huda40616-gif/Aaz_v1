"""Build and validate offline audit-anchor payloads.

This module never handles a private key or signs data. Signature checking is
delegated to an explicitly supplied verifier and pinned signer fingerprint;
without both, signed-anchor status remains UNVERIFIABLE.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import base64
from datetime import datetime, timezone
from typing import Any
from pathlib import Path

from security.audit import verify_event_chain


ANCHOR_FORMAT = "agentic-ai-zero-audit-anchor-v2"
LOG_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")
ANCHOR_FIELDS = {
    "format",
    "log_id",
    "anchor_sequence",
    "event_count",
    "last_sequence",
    "entry_hash",
    "previous_anchor_hash",
    "generated_at",
}
DEFAULT_MAX_AUDIT_BYTES = 64 * 1024 * 1024


def read_audit_segments_readonly(
    paths: list[Path | str],
    *,
    allowed_root: Path | str,
    max_total_bytes: int = DEFAULT_MAX_AUDIT_BYTES,
) -> list[dict[str, Any]]:
    """Read explicit JSONL segments without printing or modifying them.

    All paths must be regular files directly under ``allowed_root``. Callers
    choose segment order explicitly (oldest retained segment first). This
    helper is for an Owner-operated anchor workflow; the agent must not run it
    against application logs without separate authorization.
    """
    if not isinstance(paths, list) or not paths:
        raise ValueError("Daftar segmen audit tidak valid.")
    if (
        not isinstance(max_total_bytes, int)
        or isinstance(max_total_bytes, bool)
        or max_total_bytes < 1
    ):
        raise ValueError("Batas ukuran audit tidak valid.")

    try:
        root = Path(allowed_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ValueError("Root audit tidak dapat diresolusikan.") from exc
    if not root.is_dir():
        raise ValueError("Root audit bukan direktori.")

    directory_flags = os.O_RDONLY
    if hasattr(os, "O_DIRECTORY"):
        directory_flags |= os.O_DIRECTORY
    if hasattr(os, "O_CLOEXEC"):
        directory_flags |= os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        directory_flags |= os.O_NOFOLLOW

    try:
        root_fd = os.open(root, directory_flags)
    except OSError as exc:
        raise ValueError("Root audit tidak dapat dibuka read-only.") from exc

    events: list[dict[str, Any]] = []
    total_bytes = 0
    try:
        for raw_path in paths:
            path = Path(raw_path).expanduser()
            candidate = path if path.is_absolute() else root / path
            try:
                parent = candidate.parent.resolve(strict=True)
            except (OSError, RuntimeError) as exc:
                raise ValueError("Path segmen audit tidak valid.") from exc
            if parent != root or candidate.name in {"", ".", ".."}:
                raise ValueError("Segmen harus langsung berada di root audit.")

            flags = os.O_RDONLY
            if hasattr(os, "O_CLOEXEC"):
                flags |= os.O_CLOEXEC
            if hasattr(os, "O_NOFOLLOW"):
                flags |= os.O_NOFOLLOW
            try:
                descriptor = os.open(
                    candidate.name,
                    flags,
                    dir_fd=root_fd,
                )
            except OSError as exc:
                raise ValueError("Segmen audit tidak dapat dibuka read-only.") from exc

            with os.fdopen(descriptor, "rb") as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode):
                    raise ValueError("Segmen audit bukan file regular.")
                remaining = max_total_bytes - total_bytes
                raw = stream.read(remaining + 1)
                if len(raw) > remaining:
                    raise ValueError("Ukuran segmen audit melebihi batas.")
                total_bytes += len(raw)

            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError("Segmen audit bukan UTF-8.") from exc

            for line in text.splitlines():
                if not line.strip():
                    raise ValueError("Segmen audit memiliki baris kosong.")
                try:
                    event = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError("Segmen memiliki baris JSON tidak valid.") from exc
                if not isinstance(event, dict):
                    raise ValueError("Baris audit bukan objek.")
                events.append(event)
    finally:
        os.close(root_fd)

    if not events:
        raise ValueError("Tidak ada event audit pada segmen.")
    return events


def build_anchor_payload(
    events: list[dict[str, Any]],
    *,
    log_id: str,
    anchor_sequence: int = 0,
    previous_anchor_hash: str | None = None,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Bangun metadata minimal untuk checkpoint yang akan ditandatangani Owner."""
    if not isinstance(log_id, str) or not LOG_ID_PATTERN.fullmatch(log_id):
        raise ValueError("Log ID anchor tidak valid.")
    if not isinstance(events, list) or not events:
        raise ValueError("Event audit kosong atau tidak valid.")

    chain = verify_event_chain(events)
    if chain["status"] != "VALID":
        raise ValueError(
            "Rantai audit tidak lengkap/terverifikasi lokal; anchor tidak dibuat."
        )

    last = events[-1]
    sequence = last.get("sequence")
    digest = last.get("entry_hash", last.get("hash"))
    if (
        not isinstance(sequence, int)
        or isinstance(sequence, bool)
        or sequence < 0
        or not isinstance(digest, str)
        or not HASH_PATTERN.fullmatch(digest)
    ):
        raise ValueError("Tail audit tidak valid untuk anchor.")

    if (
        not isinstance(anchor_sequence, int)
        or isinstance(anchor_sequence, bool)
        or anchor_sequence < 0
    ):
        raise ValueError("Urutan anchor tidak valid.")

    if (anchor_sequence == 0) != (previous_anchor_hash is None):
        raise ValueError(
            "Anchor awal tidak boleh memiliki predecessor; anchor berikutnya "
            "wajib merujuk anchor sebelumnya."
        )

    if len(events) != sequence + 1:
        raise ValueError(
            "Jumlah event tidak membuktikan prefix lengkap dari genesis."
        )

    if previous_anchor_hash is not None and (
        not isinstance(previous_anchor_hash, str)
        or not HASH_PATTERN.fullmatch(previous_anchor_hash)
    ):
        raise ValueError("Hash anchor sebelumnya tidak valid.")

    if generated_at is None:
        generated_at = datetime.now(timezone.utc).isoformat()
    if not isinstance(generated_at, str) or not generated_at:
        raise ValueError("Waktu anchor tidak valid.")

    return {
        "format": ANCHOR_FORMAT,
        "log_id": log_id,
        "anchor_sequence": anchor_sequence,
        "event_count": len(events),
        "last_sequence": sequence,
        "entry_hash": digest,
        "previous_anchor_hash": previous_anchor_hash,
        "generated_at": generated_at,
    }


def build_anchor_payload_from_files(
    paths: list[Path | str],
    *,
    allowed_root: Path | str,
    log_id: str,
    anchor_sequence: int = 0,
    previous_anchor_hash: str | None = None,
    generated_at: str | None = None,
    max_total_bytes: int = DEFAULT_MAX_AUDIT_BYTES,
) -> dict[str, Any]:
    """Read explicitly selected retained segments and build minimal payload."""
    events = read_audit_segments_readonly(
        paths,
        allowed_root=allowed_root,
        max_total_bytes=max_total_bytes,
    )
    return build_anchor_payload(
        events,
        log_id=log_id,
        anchor_sequence=anchor_sequence,
        previous_anchor_hash=previous_anchor_hash,
        generated_at=generated_at,
    )


def validate_anchor_payload(payload: dict[str, Any]) -> None:
    """Validate payload structure; this is not signature verification."""
    if not isinstance(payload, dict) or set(payload) != ANCHOR_FIELDS:
        raise ValueError("Schema anchor tidak valid.")
    if payload["format"] != ANCHOR_FORMAT:
        raise ValueError("Versi anchor tidak didukung.")
    if (
        not isinstance(payload["log_id"], str)
        or not LOG_ID_PATTERN.fullmatch(payload["log_id"])
    ):
        raise ValueError("Log ID anchor tidak valid.")
    anchor_sequence = payload["anchor_sequence"]
    if (
        not isinstance(anchor_sequence, int)
        or isinstance(anchor_sequence, bool)
        or anchor_sequence < 0
    ):
        raise ValueError("Urutan anchor tidak valid.")
    if (anchor_sequence == 0) != (payload["previous_anchor_hash"] is None):
        raise ValueError("Relasi anchor predecessor tidak valid.")
    if (
        not isinstance(payload["event_count"], int)
        or isinstance(payload["event_count"], bool)
        or payload["event_count"] < 1
    ):
        raise ValueError("Jumlah event anchor tidak valid.")
    if (
        not isinstance(payload["last_sequence"], int)
        or isinstance(payload["last_sequence"], bool)
        or payload["last_sequence"] < 0
    ):
        raise ValueError("Sequence anchor tidak valid.")
    if (
        not isinstance(payload["entry_hash"], str)
        or not HASH_PATTERN.fullmatch(payload["entry_hash"])
    ):
        raise ValueError("Entry hash anchor tidak valid.")
    previous = payload["previous_anchor_hash"]
    if previous is not None and (
        not isinstance(previous, str) or not HASH_PATTERN.fullmatch(previous)
    ):
        raise ValueError("Hash anchor sebelumnya tidak valid.")
    if not isinstance(payload["generated_at"], str) or not payload["generated_at"]:
        raise ValueError("Waktu anchor tidak valid.")
    if payload["event_count"] != payload["last_sequence"] + 1:
        raise ValueError("Anchor tidak mencakup prefix lengkap dari genesis.")


def canonical_anchor_bytes(payload: dict[str, Any]) -> bytes:
    """Serialisasi kanonik yang dapat ditandatangani Owner secara offline."""
    validate_anchor_payload(payload)
    return json.dumps(
        payload,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def anchor_payload_sha256(payload: dict[str, Any]) -> str:
    """Digest a payload for linkage; this digest is not a signature."""
    return hashlib.sha256(canonical_anchor_bytes(payload)).hexdigest()


def verify_signed_anchor_chain(
    envelopes: list[dict[str, Any]],
    *,
    trusted_fingerprint: str | None,
    signature_verifier=None,
) -> dict[str, Any]:
    """Validate anchor ordering and delegate signature verification.

    The project does not ship a cryptographic signature backend or a trusted
    public key. Without both an Owner-pinned fingerprint and an explicitly
    supplied verifier, the result is UNVERIFIABLE, never PASS.
    """
    if not isinstance(envelopes, list) or not envelopes:
        return {
            "ok": False,
            "status": "MISSING",
            "findings": ["Tidak ada signed anchor untuk diverifikasi."],
        }

    findings: list[str] = []
    previous_payload: dict[str, Any] | None = None
    signatures_available = (
        isinstance(trusted_fingerprint, str)
        and bool(trusted_fingerprint.strip())
        and callable(signature_verifier)
    )
    signature_failure = False
    chain_failure = False
    missing_anchor = False
    missing_signature = False

    for index, envelope in enumerate(envelopes):
        if not isinstance(envelope, dict) or set(envelope) != {
            "payload",
            "signature",
            "signer_fingerprint",
        }:
            findings.append(f"Anchor envelope[{index}] tidak valid.")
            chain_failure = True
            continue

        payload = envelope["payload"]
        try:
            validate_anchor_payload(payload)
        except (TypeError, ValueError, KeyError):
            findings.append(f"Payload anchor[{index}] tidak valid.")
            chain_failure = True
            continue

        if payload["anchor_sequence"] != index:
            findings.append(f"Urutan anchor[{index}] hilang atau tidak berurutan.")
            missing_anchor = True

        if previous_payload is not None:
            if payload["log_id"] != previous_payload["log_id"]:
                findings.append("Anchor chain mencampur log_id.")
                chain_failure = True
            expected_previous = anchor_payload_sha256(previous_payload)
            if payload["previous_anchor_hash"] != expected_previous:
                findings.append("Link previous_anchor_hash tidak cocok.")
                chain_failure = True
            if payload["last_sequence"] <= previous_payload["last_sequence"]:
                findings.append("Sequence anchor tidak meningkat.")
                chain_failure = True
        elif payload["anchor_sequence"] != 0:
            findings.append("Anchor chain tidak dimulai dari sequence nol.")
            missing_anchor = True

        fingerprint = envelope["signer_fingerprint"]
        signature_text = envelope["signature"]
        if signature_text == "":
            findings.append(f"Signature anchor[{index}] tidak tersedia.")
            missing_signature = True
        elif not isinstance(fingerprint, str) or not isinstance(signature_text, str):
            findings.append(f"Signature metadata anchor[{index}] tidak valid.")
            signature_failure = True
        elif trusted_fingerprint and fingerprint != trusted_fingerprint:
            findings.append(f"Signer anchor[{index}] tidak cocok dengan trust pin.")
            signature_failure = True
        elif signatures_available:
            try:
                signature = base64.b64decode(signature_text, validate=True)
                if not signature:
                    raise ValueError("Empty signature.")
                verified = signature_verifier(
                    canonical_anchor_bytes(payload),
                    signature,
                    fingerprint,
                )
            except Exception:
                verified = False
            if verified is not True:
                findings.append(f"Signature anchor[{index}] tidak valid.")
                signature_failure = True

        previous_payload = payload

    if signature_failure or chain_failure:
        status = "TAMPERED"
    elif missing_anchor:
        status = "MISSING"
    elif missing_signature:
        status = "MISSING"
    elif not signatures_available:
        status = "UNVERIFIABLE"
        findings.append(
            "Trust fingerprint dan verifier tanda tangan tepercaya belum tersedia."
        )
    else:
        status = "VALID"

    return {
        "ok": status == "VALID",
        "status": status,
        "findings": findings,
        "last_anchor_hash": (
            anchor_payload_sha256(previous_payload)
            if previous_payload is not None
            else None
        ),
        "last_sequence": (
            previous_payload["last_sequence"]
            if previous_payload is not None
            else None
        ),
    }


def verify_events_against_signed_anchors(
    events: list[dict[str, Any]],
    envelopes: list[dict[str, Any]],
    *,
    trusted_fingerprint: str | None,
    signature_verifier=None,
) -> dict[str, Any]:
    """Compare the supplied full local chain with its final signed checkpoint."""
    anchor_result = verify_signed_anchor_chain(
        envelopes,
        trusted_fingerprint=trusted_fingerprint,
        signature_verifier=signature_verifier,
    )
    if anchor_result["status"] != "VALID":
        return anchor_result

    local_result = verify_event_chain(events)
    if local_result["status"] != "VALID":
        return {
            **local_result,
            "ok": False,
            "external_anchor_status": "TRUSTED",
        }

    payload = envelopes[-1]["payload"]
    if len(events) < payload["event_count"]:
        return {
            "ok": False,
            "status": "MISSING",
            "external_anchor_status": "TRUSTED",
            "findings": [
                "Riwayat lokal lebih pendek daripada prefix pada signed anchor."
            ],
        }
    if len(events) > payload["event_count"]:
        return {
            "ok": False,
            "status": "INCOMPLETE",
            "external_anchor_status": "TRUSTED",
            "findings": [
                "Ada suffix setelah signed anchor yang belum memiliki anchor."
            ],
        }

    last = events[-1]
    if (
        last.get("sequence") != payload["last_sequence"]
        or last.get("entry_hash", last.get("hash")) != payload["entry_hash"]
    ):
        return {
            "ok": False,
            "status": "TAMPERED",
            "external_anchor_status": "TRUSTED",
            "findings": [
                "Tail lokal tidak cocok dengan signed anchor tepercaya."
            ],
        }

    return {
        **local_result,
        "ok": True,
        "status": "VALID",
        "external_anchor_status": "TRUSTED",
    }
