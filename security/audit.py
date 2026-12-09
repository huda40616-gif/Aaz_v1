"""Pencatatan aktivitas keamanan Agentic AI Zero."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

from security.redaction import redact_value


MAX_DETAILS_BYTES = 8 * 1024
MAX_DETAIL_STRING = 500
DEFAULT_MAX_LOG_BYTES = 2 * 1024 * 1024
DEFAULT_BACKUP_COUNT = 3


class AuditLogger:
    """Mencatat peristiwa JSON Lines dengan redaksi dan retensi terbatas.

    Log aktif dibatasi ``max_bytes``. Saat melewati batas, file diputar
    menjadi ``<nama>.1``, ``.2``, ... hingga ``backup_count``. Kebijakan
    retensi ditulis ke ``<nama>.retention.json`` agar penghapusan bukti lama
    terdokumentasi dan dapat diaudit.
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

        self.log_path = Path(log_path)
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self._lock = Lock()
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._restrict_permissions()
        self._write_retention_manifest()

    @property
    def retention_manifest_path(self) -> Path:
        return self.log_path.with_name(self.log_path.name + ".retention.json")

    def _restrict_permissions(self, *paths: Path) -> None:
        """Batasi metadata audit ke pemilik proses (0600) bila didukung."""
        for path in (self.log_path, *paths):
            try:
                if path.is_symlink():
                    continue
                if path.exists():
                    os.chmod(path, 0o600)
            except OSError:
                pass

    @staticmethod
    def _safe_flags(base: int) -> int:
        flags = base
        if hasattr(os, "O_CLOEXEC"):
            flags |= os.O_CLOEXEC
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        return flags

    def _write_retention_manifest(self) -> None:
        manifest = {
            "policy": {
                "max_bytes_per_file": self.max_bytes,
                "backup_count": self.backup_count,
                "max_total_bytes": self.max_bytes * (self.backup_count + 1),
                "rotation": "numbered",
                "note": (
                    "Bukti tertua di luar backup_count dihapus saat rotasi. "
                    "Periode retensi bergantung pada volume event."
                ),
            },
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "files": [
                self.log_path.name,
                *[
                    f"{self.log_path.name}.{index}"
                    for index in range(1, self.backup_count + 1)
                ],
            ],
        }
        payload = (
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
        ).encode("utf-8")

        try:
            # O_NOFOLLOW mencegah manifest menimpa target symlink.
            flags = self._safe_flags(
                os.O_WRONLY | os.O_CREAT | os.O_TRUNC
            )
            descriptor = os.open(
                self.retention_manifest_path,
                flags,
                0o600,
            )
            try:
                os.write(descriptor, payload)
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            self._restrict_permissions(self.retention_manifest_path)
        except OSError:
            # Manifest bersifat dokumentasi; kegagalan menulis tidak boleh
            # menghentikan audit utama. Symlink ditolak oleh O_NOFOLLOW.
            pass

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

    def record(
        self,
        event: str,
        *,
        task_id: str | None = None,
        status: str = "info",
        details: dict | None = None,
    ) -> None:
        if not event or len(event) > 200:
            raise ValueError("Nama peristiwa tidak valid.")

        if not isinstance(status, str) or not status or len(status) > 50:
            raise ValueError("Status peristiwa tidak valid.")

        if task_id is not None and (
            not isinstance(task_id, str) or not task_id or len(task_id) > 200
        ):
            raise ValueError("Task ID audit tidak valid.")

        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "task_id": task_id,
            "status": status,
            "details": self._sanitize_details(details),
        }

        line = json.dumps(
            entry,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )

        encoded_line = (line + "\n").encode("utf-8")

        # Satu event tidak boleh melebihi batas rotasi; jika terjadi,
        # ganti detail dengan penanda agar file aktif tetap dalam batas.
        if len(encoded_line) > self.max_bytes:
            entry["details"] = {
                "truncated": True,
                "reason": "event_exceeds_max_bytes",
                "original_bytes": len(encoded_line),
            }
            line = json.dumps(
                entry,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
            encoded_line = (line + "\n").encode("utf-8")

        with self._lock:
            rotated = self._rotate_if_needed(len(encoded_line))

            # O_NOFOLLOW mencegah penulisan audit ke target symlink.
            flags = self._safe_flags(
                os.O_WRONLY | os.O_CREAT | os.O_APPEND
            )
            descriptor = os.open(self.log_path, flags, 0o600)
            with os.fdopen(descriptor, "a", encoding="utf-8") as file:
                file.write(line + "\n")
                file.flush()

            self._restrict_permissions()

            if rotated:
                self._write_retention_manifest()

    def _rotate_if_needed(self, incoming_bytes: int) -> bool:
        if self.log_path.is_symlink():
            raise OSError("Audit log symlink ditolak.")

        try:
            current_size = self.log_path.stat().st_size
        except FileNotFoundError:
            return False

        if current_size + incoming_bytes <= self.max_bytes:
            return False

        # Geser bukti bernomor, buang yang melewati backup_count.
        oldest = self.log_path.with_name(
            f"{self.log_path.name}.{self.backup_count}"
        )
        try:
            if oldest.exists():
                oldest.unlink()
        except OSError:
            pass

        for index in range(self.backup_count - 1, 0, -1):
            source = self.log_path.with_name(
                f"{self.log_path.name}.{index}"
            )
            target = self.log_path.with_name(
                f"{self.log_path.name}.{index + 1}"
            )
            try:
                if source.exists():
                    source.replace(target)
            except OSError:
                pass

        rotated = self.log_path.with_name(self.log_path.name + ".1")

        try:
            self.log_path.replace(rotated)
        except OSError:
            # Jika rotasi gagal, kosongkan file aktif agar batas terjaga.
            try:
                with self.log_path.open("w", encoding="utf-8"):
                    pass
            except OSError:
                pass

        return True

    def _read_file(self, path: Path) -> list[dict]:
        if not path.exists():
            return []

        events = []

        with path.open("r", encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    try:
                        events.append(json.loads(line))
                    except json.JSONDecodeError:
                        # Baris audit rusak tidak boleh menghentikan verifikasi.
                        events.append(
                            {
                                "event": "audit_line_invalid",
                                "status": "error",
                                "details": {},
                            }
                        )

        return events

    def read_events(self, *, include_rotated: bool = False) -> list[dict]:
        with self._lock:
            if not include_rotated:
                return self._read_file(self.log_path)

            events: list[dict] = []

            for index in range(self.backup_count, 0, -1):
                events.extend(
                    self._read_file(
                        self.log_path.with_name(
                            f"{self.log_path.name}.{index}"
                        )
                    )
                )

            events.extend(self._read_file(self.log_path))
            return events
