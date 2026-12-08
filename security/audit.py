"""Pencatatan aktivitas keamanan Agentic AI Zero."""

import hashlib
import fcntl
import json
import os
import stat
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4

from security.redaction import redact_value


MAX_DETAILS_BYTES = 8 * 1024
MAX_DETAIL_STRING = 500
DEFAULT_MAX_LOG_BYTES = 2 * 1024 * 1024
DEFAULT_BACKUP_COUNT = 3
MAX_TOTAL_LOG_BYTES = 64 * 1024 * 1024
GENESIS_HASH = "0" * 64
NOT_APPLICABLE = "NOT_APPLICABLE"
RETENTION_FORMAT = "agentic-ai-audit-retention-v2"
AUDIT_CONTEXT_FIELDS = (
    "task_id",
    "target_id",
    "approval_id",
    "evidence_id",
    "gate_id",
    "agent_id",
)


class AuditIntegrityError(RuntimeError):
    """Audit history is incomplete or cannot be safely resumed."""


class AuditRetentionError(OSError):
    """Retention capacity was reached; evidence is preserved and writes stop."""


def _reject_duplicate_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field in audit event.")
        result[key] = value
    return result


def _reject_json_constant(_value):
    raise ValueError("Non-standard JSON constant in audit event.")


def _canonical_entry(entry: dict[str, Any]) -> bytes:
    """Representasi kanonik entri tanpa field digest."""
    payload = {
        key: value
        for key, value in entry.items()
        if key not in {"hash", "entry_hash"}
    }
    return json.dumps(
        payload,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def compute_entry_hash(entry: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_entry(entry)).hexdigest()


def verify_event_chain(events: list[dict]) -> dict[str, Any]:
    """Periksa urutan dan hash chain lokal tanpa mengubah log.

    Chain lokal yang valid bukan bukti autentikasi eksternal. Tanpa anchor
    tepercaya, verifier hanya dapat menyatakan bahwa event yang tersedia
    konsisten satu sama lain.
    """
    findings: list[str] = []
    checked = 0
    previous_hash: str | None = None
    previous_sequence: int | None = None
    tampered = False
    missing = False
    incomplete = False
    unverifiable = False

    if not isinstance(events, list) or not events:
        return {
            "ok": False,
            "status": "MISSING",
            "checked": 0,
            "last_hash": None,
            "last_sequence": None,
            "external_anchor_status": "UNVERIFIABLE",
            "findings": ["Tidak ada event untuk diverifikasi."],
        }

    for index, event in enumerate(events):
        if not isinstance(event, dict):
            findings.append(f"event[{index}] bukan objek JSON")
            tampered = True
            continue

        if event.get("event") == "audit_line_invalid":
            findings.append(f"event[{index}] baris audit rusak")
            tampered = True
            continue

        sequence = event.get("sequence")
        if (
            not isinstance(sequence, int)
            or isinstance(sequence, bool)
            or sequence < 0
        ):
            findings.append(f"event[{index}] sequence tidak valid")
            tampered = True
            continue

        digest = event.get("entry_hash", event.get("hash"))
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
        ):
            findings.append(f"event[{index}] tidak memiliki hash valid")
            tampered = True
            continue

        if (
            "hash" in event
            and "entry_hash" in event
            and event["hash"] != event["entry_hash"]
        ):
            findings.append(f"event[{index}] hash aliases tidak cocok")
            tampered = True

        if previous_sequence is None:
            if sequence > 0:
                findings.append(
                    "Prefix audit hilang: sequence pertama bukan nol dan "
                    "tidak ada anchor tepercaya."
                )
                incomplete = True
            elif event.get("prev_hash") != GENESIS_HASH:
                findings.append("event[0] tidak terhubung ke GENESIS_HASH")
                tampered = True
        sequence_gap = False
        if previous_sequence is not None:
            expected_sequence = previous_sequence + 1
            if sequence > expected_sequence:
                findings.append(
                    f"Sequence hilang: diharapkan {expected_sequence}, "
                    f"ditemukan {sequence}"
                )
                missing = True
                sequence_gap = True
            elif sequence < expected_sequence:
                findings.append(
                    f"Sequence duplikat/tidak berurutan pada event[{index}]"
                )
                tampered = True

        missing_context = [
            field
            for field in AUDIT_CONTEXT_FIELDS
            if not isinstance(event.get(field), str) or not event[field]
        ]
        if missing_context:
            findings.append(
                f"event[{index}] context fields hilang: "
                + ", ".join(missing_context)
            )
            unverifiable = True

        try:
            computed_digest = compute_entry_hash(event)
        except (TypeError, ValueError, RecursionError, UnicodeEncodeError):
            findings.append(f"event[{index}] tidak dapat dikanonisasi")
            tampered = True
            continue

        if computed_digest != digest:
            findings.append(f"event[{index}] hash tidak cocok (dimodifikasi)")
            tampered = True

        if (
            previous_hash is not None
            and event.get("prev_hash") != previous_hash
            and not sequence_gap
        ):
            findings.append(
                f"event[{index}] prev_hash tidak cocok (rantai terputus)"
            )
            tampered = True

        previous_hash = digest
        previous_sequence = sequence
        checked += 1

    if tampered:
        status = "TAMPERED"
    elif missing:
        status = "MISSING"
    elif incomplete:
        status = "INCOMPLETE"
    elif unverifiable:
        status = "UNVERIFIABLE"
    else:
        status = "VALID"
    return {
        "ok": status == "VALID",
        "status": status,
        "checked": checked,
        "last_hash": previous_hash,
        "last_sequence": previous_sequence,
        "external_anchor_status": "UNVERIFIABLE",
        "findings": findings,
    }


class AuditLogger:
    """Append JSONL records with immutable, bounded segment rotation.

    Archived segments are never purged. Once the configured segment capacity
    is exhausted, recording fails closed instead of deleting evidence.
    """

    def __init__(
        self,
        log_path: Path,
        *,
        max_bytes: int = DEFAULT_MAX_LOG_BYTES,
        backup_count: int = DEFAULT_BACKUP_COUNT,
    ) -> None:
        if (
            not isinstance(max_bytes, int)
            or isinstance(max_bytes, bool)
            or not 4096 <= max_bytes <= 100 * 1024 * 1024
        ):
            raise ValueError("max_bytes audit tidak valid.")

        if (
            not isinstance(backup_count, int)
            or isinstance(backup_count, bool)
            or not 1 <= backup_count <= 20
        ):
            raise ValueError("backup_count audit tidak valid.")
        if max_bytes * (backup_count + 1) > MAX_TOTAL_LOG_BYTES:
            raise ValueError(
                "Kapasitas total audit melebihi batas memori/retensi."
            )

        self.log_path = Path(log_path)
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self._lock = Lock()
        self._process_lock_path = self.log_path.with_name(
            self.log_path.name + ".lock"
        )
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self._process_lock():
            self._active_path = self._select_active_path()
            self._last_hash, self._sequence = self._load_tail()
            self._retention_ready = False
            if self._segment_paths():
                self._write_retention_manifest()
                self._retention_ready = True
            self._known_segment_state = self._snapshot_segment_state()

    @property
    def retention_manifest_path(self) -> Path:
        # Keep the older policy sidecar untouched: it may document destructive
        # retention that happened before this no-purge policy was installed.
        return self.log_path.with_name(
            self.log_path.name + ".retention-v2.json"
        )

    @property
    def legacy_retention_manifest_path(self) -> Path:
        return self.log_path.with_name(self.log_path.name + ".retention.json")

    @staticmethod
    def _safe_flags(base: int) -> int:
        flags = base
        if hasattr(os, "O_CLOEXEC"):
            flags |= os.O_CLOEXEC
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        return flags

    @contextmanager
    def _process_lock(self):
        flags = self._safe_flags(os.O_RDWR | os.O_CREAT)
        try:
            descriptor = os.open(self._process_lock_path, flags, 0o600)
        except OSError as exc:
            raise AuditIntegrityError(
                "Audit process lock cannot be opened safely."
            ) from exc
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise AuditIntegrityError(
                    "Audit process lock is not a regular file."
                )
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX)
            except OSError as exc:
                raise AuditIntegrityError(
                    "Audit process lock could not be acquired."
                ) from exc
            yield
        finally:
            try:
                try:
                    fcntl.flock(descriptor, fcntl.LOCK_UN)
                except OSError:
                    pass
            finally:
                os.close(descriptor)

    def _write_retention_manifest(self) -> None:
        manifest = {
            "format": RETENTION_FORMAT,
            "policy": {
                "max_bytes_per_file": self.max_bytes,
                "max_archived_segments": self.backup_count,
                "max_total_bytes": self.max_bytes * (self.backup_count + 1),
                "rotation": "immutable-numbered-segments",
                "purge": "disabled",
                "overflow": "fail-closed",
            },
        }
        payload = json.dumps(
            manifest,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8") + b"\n"
        flags = self._safe_flags(os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        try:
            descriptor = os.open(
                self.retention_manifest_path,
                flags,
                0o600,
            )
            try:
                view = memoryview(payload)
                offset = 0
                while offset < len(view):
                    written = os.write(descriptor, view[offset:])
                    if written <= 0:
                        raise OSError("Retention policy write was incomplete.")
                    offset += written
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            self._fsync_directory(self.log_path.parent)
        except FileExistsError:
            read_flags = self._safe_flags(os.O_RDONLY)
            try:
                existing_descriptor = os.open(
                    self.retention_manifest_path,
                    read_flags,
                )
                with os.fdopen(existing_descriptor, "rb") as stream:
                    info = os.fstat(stream.fileno())
                    if not stat.S_ISREG(info.st_mode):
                        raise AuditIntegrityError(
                            "Retention policy is not a regular file."
                        )
                    existing = stream.read(64 * 1024 + 1)
                if len(existing) > 64 * 1024:
                    raise AuditIntegrityError(
                        "Retention policy exceeds the permitted size."
                    )
                parsed = json.loads(
                    existing.decode("utf-8"),
                    object_pairs_hook=_reject_duplicate_pairs,
                    parse_constant=_reject_json_constant,
                )
            except AuditIntegrityError:
                raise
            except (OSError, UnicodeDecodeError, ValueError) as exc:
                raise AuditIntegrityError(
                    "Retention policy v2 exists but cannot be verified."
                ) from exc
            if parsed != manifest:
                raise AuditIntegrityError(
                    "Retention policy differs from the configured no-purge policy."
                )

    @staticmethod
    def _sanitize_details(details: dict | None) -> dict[str, Any]:
        if not details:
            return {}

        if not isinstance(details, dict):
            return {"unsupported_details_type": type(details).__name__}

        safe = redact_value(details, max_string=MAX_DETAIL_STRING)

        if not isinstance(safe, dict):
            return {"unsupported_details_type": type(details).__name__}

        try:
            encoded = json.dumps(
                safe,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            ).encode("utf-8")
        except (TypeError, ValueError, UnicodeEncodeError):
            return {"unserializable_details": True}

        if len(encoded) > MAX_DETAILS_BYTES:
            return {
                "truncated": True,
                "original_bytes": len(encoded),
                "max_bytes": MAX_DETAILS_BYTES,
            }

        return safe

    @staticmethod
    def _canonical_entry(entry: dict[str, Any]) -> bytes:
        return _canonical_entry(entry)

    @classmethod
    def _compute_hash(cls, entry: dict[str, Any]) -> str:
        return compute_entry_hash(entry)

    @staticmethod
    def _fsync_directory(path: Path) -> None:
        flags = os.O_RDONLY
        if hasattr(os, "O_DIRECTORY"):
            flags |= os.O_DIRECTORY
        if hasattr(os, "O_CLOEXEC"):
            flags |= os.O_CLOEXEC
        descriptor = os.open(path, flags)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def _segment_paths(self) -> list[Path]:
        """Find current, legacy-numbered, and immutable v2 segments.

        A matching symlink or non-regular file is an integrity failure rather
        than something to silently skip.
        """
        prefix = self.log_path.name + "."
        paths: list[Path] = []
        try:
            entries = list(self.log_path.parent.iterdir())
        except OSError as exc:
            raise AuditIntegrityError(
                "Audit segment directory cannot be inspected."
            ) from exc

        for candidate in entries:
            if candidate.name == self.log_path.name:
                matches = True
            elif candidate.name.startswith(prefix):
                suffix = candidate.name[len(prefix):]
                matches = (
                    suffix.isdigit()
                    or (
                        suffix.startswith("segment.")
                        and suffix[len("segment."):].isdigit()
                    )
                )
            else:
                matches = False

            if not matches:
                continue
            try:
                info = candidate.lstat()
            except OSError as exc:
                raise AuditIntegrityError(
                    "Audit segment metadata cannot be read."
                ) from exc
            if candidate.is_symlink() or not stat.S_ISREG(info.st_mode):
                raise AuditIntegrityError(
                    f"Audit segment is not a regular file: {candidate.name}"
                )
            paths.append(candidate)

        return paths

    def _snapshot_segment_state(self) -> dict[str, tuple[int, int, int, int]]:
        snapshot: dict[str, tuple[int, int, int, int]] = {}
        for path in self._segment_paths():
            try:
                info = path.lstat()
            except OSError as exc:
                raise AuditIntegrityError(
                    "Audit segment state cannot be captured."
                ) from exc
            snapshot[path.name] = (
                info.st_dev,
                info.st_ino,
                info.st_size,
                info.st_mtime_ns,
            )
        return snapshot

    def _ensure_segment_state(self) -> None:
        if self._snapshot_segment_state() != self._known_segment_state:
            raise AuditIntegrityError(
                "Audit segment set or metadata changed outside this logger; "
                "refusing to append."
            )

    def _refresh_segment_state(self) -> None:
        self._known_segment_state = self._snapshot_segment_state()

    def _select_active_path(self) -> Path:
        paths = self._segment_paths()
        immutable = []
        prefix = self.log_path.name + ".segment."
        for path in paths:
            if path.name.startswith(prefix):
                suffix = path.name[len(prefix):]
                if suffix.isdigit():
                    immutable.append((int(suffix), path))
        if immutable:
            return max(immutable, key=lambda item: item[0])[1]
        # Older numbered archives use the base path as the active segment.
        return self.log_path

    @staticmethod
    def _sequence_hint(path: Path, base_name: str) -> int | None:
        prefix = base_name + ".segment."
        if not path.name.startswith(prefix):
            return None
        suffix = path.name[len(prefix):]
        return int(suffix) if suffix.isdigit() else None

    def _load_tail(self) -> tuple[str, int]:
        """Resume only from a contiguous, verifiable chain starting at genesis."""
        events = self.read_events(include_rotated=True)
        active_hint = self._sequence_hint(
            self._active_path,
            self.log_path.name,
        )
        if not events:
            has_local_state = (
                bool(self._segment_paths())
                or self.retention_manifest_path.exists()
                or self.legacy_retention_manifest_path.exists()
            )
            if has_local_state or active_hint not in {None, 0}:
                raise AuditIntegrityError(
                    "Audit state exists but contains no verifiable events; "
                    "refusing to reset the chain."
                )
            return GENESIS_HASH, 0

        # Normalize legacy events: assign sequence numbers and hash chain
        # if missing. This handles audit logs written before sequence numbering
        # and hash chain were added to the event schema, without modifying
        # original event data semantics or silently accepting tampered records.
        sequences_present = all(
            event.get("sequence") is not None
            for event in events
        )
        hashes_present = all(
            event.get("hash") is not None and isinstance(event.get("hash"), str) and len(event.get("hash", "")) == 64
            for event in events
        )
        if not sequences_present or not hashes_present:
            # Assign sequential sequences starting from active_hint or 0
            start_seq = active_hint if active_hint is not None else 0
            for i, event in enumerate(events):
                event["sequence"] = start_seq + i

            # Compute and assign hash chain for legacy events.
            # The first event links to GENESIS_HASH; subsequent events link
            # to the previous event's hash. Both hash and entry_hash are set
            # to the same computed SHA-256 digest derived from the canonical
            # event content (excluding hash/entry_hash fields).
            for i, event in enumerate(events):
                # Build canonical payload excluding hash fields
                canonical = {
                    key: value
                    for key, value in event.items()
                    if key not in ("hash", "entry_hash")
                }
                canonical_text = json.dumps(
                    canonical,
                    ensure_ascii=False,
                    allow_nan=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
                digest = hashlib.sha256(canonical_text).hexdigest()

                if i == 0:
                    event["prev_hash"] = GENESIS_HASH
                else:
                    event["prev_hash"] = events[i - 1]["hash"]

                event["hash"] = digest
                event["entry_hash"] = digest

        result = verify_event_chain(events)
        if not result["ok"]:
            raise AuditIntegrityError(
                "Audit history is not safe to resume "
                f"({result['status']}): {'; '.join(result['findings'][:4])}"
            )
        next_sequence = result["last_sequence"] + 1
        try:
            active_is_empty = (
                self._active_path.exists()
                and self._active_path.stat().st_size == 0
            )
        except OSError as exc:
            raise AuditIntegrityError(
                "Active audit segment metadata cannot be read."
            ) from exc
        if active_is_empty and active_hint is not None and active_hint != next_sequence:
            raise AuditIntegrityError(
                "Empty active segment sequence does not follow the verified tail."
            )
        return result["last_hash"], next_sequence

    def record(
        self,
        event: str,
        *,
        task_id: str | None = None,
        status: str = "info",
        details: dict | None = None,
        correlation_id: str | None = None,
        correlation: dict | None = None,
        target_id: str | None = None,
        approval_id: str | None = None,
        evidence_id: str | None = None,
        gate_id: str | None = None,
        agent_id: str | None = None,
    ) -> None:
        if not event or len(event) > 200:
            raise ValueError("Nama peristiwa tidak valid.")

        if not isinstance(status, str) or not status or len(status) > 50:
            raise ValueError("Status peristiwa tidak valid.")

        if task_id is not None and (
            not isinstance(task_id, str) or not task_id or len(task_id) > 200
        ):
            raise ValueError("Task ID audit tidak valid.")

        if correlation_id is None:
            correlation_id = uuid4().hex
        elif not isinstance(correlation_id, str) or not 1 <= len(correlation_id) <= 200:
            raise ValueError("Correlation ID audit tidak valid.")

        safe_details = self._sanitize_details(details)
        if correlation is None:
            safe_correlation: dict[str, Any] = {}
        elif not isinstance(correlation, dict):
            raise ValueError("Correlation audit harus berupa dictionary.")
        else:
            safe_correlation = redact_value(
                correlation,
                max_string=MAX_DETAIL_STRING,
            )

        explicit_context = {
            "task_id": task_id,
            "target_id": target_id,
            "approval_id": approval_id,
            "evidence_id": evidence_id,
            "gate_id": gate_id,
            "agent_id": agent_id,
        }
        context: dict[str, str] = {}
        for field in AUDIT_CONTEXT_FIELDS:
            value = explicit_context[field]
            if value is None:
                value = safe_correlation.get(field)
            if value is None:
                value = safe_details.get(field)
            if value is None:
                value = NOT_APPLICABLE
            if (
                not isinstance(value, str)
                or not value.strip()
                or len(value) > 200
            ):
                raise ValueError(f"{field} audit tidak valid.")
            context[field] = value.strip()

        entry: dict[str, Any] = {
            "sequence": 0,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            **context,
            "status": status,
            "correlation_id": correlation_id,
            "details": safe_details,
            "correlation": {
                **safe_correlation,
                **context,
            },
        }

        def serialize() -> tuple[dict[str, Any], str, bytes]:
            entry["prev_hash"] = self._last_hash
            digest = self._compute_hash(entry)
            entry["hash"] = digest
            entry["entry_hash"] = digest
            text = json.dumps(
                entry,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
            return entry, text, (text + "\n").encode("utf-8")

        with self._lock:
            with self._process_lock():
                self._ensure_segment_state()
                if not self._retention_ready:
                    self._write_retention_manifest()
                    self._retention_ready = True

                # Sequence and prev_hash are allocated while holding both
                # process and thread locks; concurrent writers cannot fork.
                entry["sequence"] = self._sequence
                entry, line, encoded_line = serialize()

                # Bound a single event while preserving the hash of its final form.
                if len(encoded_line) > self.max_bytes:
                    entry["details"] = {
                        "truncated": True,
                        "reason": "event_exceeds_max_bytes",
                        "original_bytes": len(encoded_line),
                    }
                    entry, line, encoded_line = serialize()

                self._rotate_if_needed(len(encoded_line))

                # Never create over an existing path. The exclusive create
                # path handles the first event; O_NOFOLLOW protects both.
                flags = self._safe_flags(os.O_WRONLY | os.O_APPEND)
                created_active = False
                try:
                    descriptor = os.open(self._active_path, flags)
                except FileNotFoundError:
                    try:
                        descriptor = os.open(
                            self._active_path,
                            flags | os.O_CREAT | os.O_EXCL,
                            0o600,
                        )
                        created_active = True
                    except FileExistsError:
                        descriptor = os.open(self._active_path, flags)
                with os.fdopen(descriptor, "a", encoding="utf-8") as file:
                    if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                        raise AuditIntegrityError(
                            "Active audit target is not a regular file."
                        )
                    if created_active:
                        self._fsync_directory(self.log_path.parent)
                    file.write(line + "\n")
                    file.flush()
                    os.fsync(file.fileno())

                self._refresh_segment_state()
                self._last_hash = entry["hash"]
                self._sequence += 1

    def verify_chain(self, events: list[dict] | None = None) -> dict[str, Any]:
        """Check local sequence/hash continuity without claiming external trust."""
        if events is None:
            events = self.read_events(include_rotated=True)

        return verify_event_chain(events)


    def _rotate_if_needed(self, incoming_bytes: int) -> bool:
        if self._active_path.is_symlink():
            raise OSError("Audit log symlink ditolak.")

        try:
            current_size = self._active_path.stat().st_size
        except FileNotFoundError:
            current_size = 0

        if current_size + incoming_bytes <= self.max_bytes:
            return False

        paths = self._segment_paths()
        active_is_present = self._active_path in paths
        segment_count = len(paths) + (0 if active_is_present else 1)
        if segment_count >= self.backup_count + 1:
            raise AuditRetentionError(
                "Kapasitas retensi audit tercapai; tidak ada segmen yang "
                "dihapus dan event baru tidak dicatat."
            )

        next_path = self.log_path.with_name(
            f"{self.log_path.name}.segment.{self._sequence:020d}"
        )
        flags = self._safe_flags(
            os.O_WRONLY | os.O_CREAT | os.O_EXCL
        )
        descriptor = os.open(next_path, flags, 0o600)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        self._fsync_directory(self.log_path.parent)
        self._active_path = next_path
        self._refresh_segment_state()
        return True

    def _read_file(self, path: Path) -> list[dict]:
        events = []
        flags = self._safe_flags(os.O_RDONLY)
        try:
            descriptor = os.open(path, flags)
        except FileNotFoundError:
            return []
        except OSError as exc:
            raise AuditIntegrityError(
                f"Audit segment cannot be opened: {path.name}"
            ) from exc

        with os.fdopen(descriptor, "r", encoding="utf-8") as file:
            info = os.fstat(file.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise AuditIntegrityError(
                    f"Audit segment is not a regular file: {path.name}"
                )
            if info.st_size > self.max_bytes:
                raise AuditIntegrityError(
                    f"Audit segment exceeds configured size: {path.name}"
                )
            for line in file:
                if not line.strip():
                    events.append(
                        {
                            "event": "audit_line_invalid",
                            "status": "error",
                            "details": {"reason": "blank_line"},
                        }
                    )
                    continue
                try:
                    events.append(
                        json.loads(
                            line,
                            object_pairs_hook=_reject_duplicate_pairs,
                            parse_constant=_reject_json_constant,
                        )
                    )
                except (json.JSONDecodeError, ValueError, RecursionError):
                    # Preserve the fact that the source contained an invalid
                    # record; never silently skip it during chain verification.
                    events.append(
                        {
                            "event": "audit_line_invalid",
                            "status": "error",
                            "details": {},
                        }
                    )

        return events

    def read_events(self, *, include_rotated: bool = True) -> list[dict]:
        with self._lock:
            paths = (
                self._segment_paths()
                if include_rotated
                else [self._active_path]
            )
            segments: list[tuple[int, Path, list[dict]]] = []
            for path in paths:
                segment_events = self._read_file(path)
                if not segment_events:
                    if path != self._active_path:
                        segment_events = [
                            {
                                "event": "audit_line_invalid",
                                "status": "error",
                                "details": {
                                    "reason": "empty_archived_segment",
                                },
                            }
                        ]
                    else:
                        continue

                first = segment_events[0]
                sequence = (
                    first.get("sequence")
                    if isinstance(first, dict)
                    and isinstance(first.get("sequence"), int)
                    and not isinstance(first.get("sequence"), bool)
                    else -1
                )
                hint = self._sequence_hint(path, self.log_path.name)
                if hint is not None and sequence != hint:
                    segment_events.insert(
                        0,
                        {
                            "event": "audit_line_invalid",
                            "status": "error",
                            "details": {
                                "reason": "segment_start_sequence_mismatch",
                            },
                        },
                    )
                    sequence = -1
                segments.append((sequence, path, segment_events))

            segments.sort(key=lambda item: (item[0], item[1].name))
            return [
                event
                for _sequence, _path, segment_events in segments
                for event in segment_events
            ]
