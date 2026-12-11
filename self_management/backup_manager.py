"""Backup Manager — Snapshot otomatis & auto-rollback untuk AAZ v2."""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from self_management.models import utc_now_iso


class BackupError(RuntimeError):
    """Kesalahan saat membuat atau memulihkan snapshot backup."""


@dataclass(frozen=True, slots=True)
class SnapshotRecord:
    snapshot_id: str
    target_path: str
    backup_path: str
    sha256: str
    created_at: str


class BackupManager:
    """Membuat restore point sebelum mutasi kode dan memulihkan jika verifikasi gagal."""

    def __init__(self, backup_root: Path | str) -> None:
        self.backup_root = Path(backup_root).resolve()
        self.backup_root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _file_sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def create_snapshot(self, target: Path | str) -> SnapshotRecord:
        target_path = Path(target).resolve()
        if not target_path.exists():
            raise BackupError(f"Target snapshot tidak ada: {target_path}")
        if target_path.is_dir():
            raise BackupError("Snapshot direktori tidak didukung; gunakan berkas target spesifik.")

        snapshot_id = f"snap_{uuid4().hex[:12]}"
        snap_dir = self.backup_root / snapshot_id
        snap_dir.mkdir(parents=True, exist_ok=True)

        backup_file = snap_dir / target_path.name
        shutil.copy2(target_path, backup_file)
        checksum = self._file_sha256(backup_file)
        created = utc_now_iso()

        manifest = {
            "snapshot_id": snapshot_id,
            "target_path": str(target_path),
            "backup_file": str(backup_file),
            "sha256": checksum,
            "created_at": created,
        }
        (snap_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return SnapshotRecord(
            snapshot_id=snapshot_id,
            target_path=str(target_path),
            backup_path=str(backup_file),
            sha256=checksum,
            created_at=created,
        )

    def restore_snapshot(self, snapshot_id: str) -> Path:
        snap_dir = self.backup_root / snapshot_id
        manifest_file = snap_dir / "manifest.json"
        if not manifest_file.is_file():
            raise BackupError(f"Manifest snapshot tidak ditemukan: {snapshot_id}")
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        backup_file = Path(manifest["backup_file"])
        target_path = Path(manifest["target_path"])
        if not backup_file.is_file():
            raise BackupError(f"Berkas backup hilang: {backup_file}")
        actual_sha = self._file_sha256(backup_file)
        if actual_sha != manifest["sha256"]:
            raise BackupError("Integritas backup tidak cocok (SHA-256 berbeda).")
        target_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backup_file, target_path)
        return target_path
