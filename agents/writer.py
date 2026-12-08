"""Writer CREATE-only Agentic AI Zero.

Writer adalah komponen terpisah dari Executor dan Agent Loop. Tugasnya hanya
membuat berkas baru di dalam workspace dengan jaminan:

* CREATE-only: berkas yang sudah ada tidak pernah ditimpa (``O_EXCL``).
* Atomic no-overwrite: payload ditulis penuh, di-``fsync``, lalu ditutup;
  kegagalan menghapus berkas parsial yang dibuat oleh Writer.
* Target ID Lock: satu ``target_id`` terikat ke satu path kanonik; upaya
  mengganti path untuk ID yang sama ditolak (target substitution).
* Path safety/TOCTOU: resolusi path dan verifikasi file descriptor dilakukan
  melalui :class:`WorkspaceGuard`, bukan pengecekan string.
* Audit: setiap penulisan dicatat tanpa menyertakan isi berkas.

Writer tidak menerima instruksi model dan tidak memilih tool. Ia hanya
melaksanakan satu permintaan tulis yang sudah diputuskan komponen lain.
"""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from runtime.cancellation import CancellationToken
from security.path_guard import PathGuardError, WorkspaceGuard
from security.target_lock import TargetLockError, TargetLockRegistry


MAX_FILE_SIZE = 2 * 1024 * 1024
CHUNK_SIZE = 64 * 1024


class WriterError(ValueError):
    """Kesalahan Writer CREATE-only."""


@dataclass(frozen=True, slots=True)
class WriteReceipt:
    """Bukti satu penulisan CREATE-only yang berhasil."""

    target_id: str
    path: str
    relative_path: str
    bytes_written: int
    sha256: str
    created_at: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Writer:
    """Membuat berkas baru secara aman dan dapat diaudit."""

    def __init__(
        self,
        workspace: Path | str,
        *,
        locks: TargetLockRegistry | None = None,
        audit: Any | None = None,
    ) -> None:
        try:
            self.guard = WorkspaceGuard(workspace)
        except (PathGuardError, OSError) as exc:
            raise WriterError(str(exc)) from None

        self.locks = locks or TargetLockRegistry()
        self.audit = audit
        if not callable(getattr(self.audit, "record", None)):
            raise WriterError("Audit wajib tersedia untuk Writer.")

    @property
    def workspace(self) -> Path:
        return self.guard.root

    @staticmethod
    def _validate(target_id: str, content: str) -> None:
        if (
            not isinstance(target_id, str)
            or not target_id.strip()
            or len(target_id) > 200
        ):
            raise WriterError("Target ID tidak valid.")

        if not isinstance(content, str):
            raise WriterError("Isi berkas harus berupa teks.")

        if not content.strip():
            raise WriterError(
                "Isi berkas kosong atau hanya whitespace ditolak."
            )

    def _write_payload(
        self,
        descriptor: int,
        payload: bytes,
        cancellation: CancellationToken | None,
    ) -> None:
        offset = 0
        while offset < len(payload):
            if cancellation is not None:
                cancellation.check()
            written = os.write(
                descriptor,
                payload[offset : offset + CHUNK_SIZE],
            )
            if written <= 0:
                raise WriterError("Penulisan berkas tidak lengkap.")
            offset += written

    def _record(
        self,
        event: str,
        *,
        target_id: str,
        relative_path: str,
        bytes_written: int,
        digest: str,
        task_id: str | None = None,
    ) -> None:
        record = getattr(self.audit, "record", None)

        if not callable(record):
            raise WriterError("Audit tidak tersedia; penulisan dibatalkan.")

        try:
            record(
                event,
                task_id=task_id,
                status="started" if event == "writer_file_create_intent" else "success",
                details={
                    "target_id": target_id,
                    "path": relative_path,
                    "bytes_written": bytes_written,
                    "sha256": digest,
                },
                correlation={
                    "task_id": task_id,
                    "target_id": target_id,
                },
            )
        except Exception as exc:
            raise WriterError("Audit gagal; status penulisan tidak dapat dicatat.") from exc

    def create(
        self,
        target_id: str,
        path: str,
        content: str,
        *,
        cancellation: CancellationToken | None = None,
        task_id: str | None = None,
    ) -> WriteReceipt:
        """Buat berkas baru; gagal jika target sudah ada atau tidak aman."""

        self._validate(target_id, content)

        try:
            payload = content.encode("utf-8")
        except UnicodeEncodeError:
            raise WriterError("Isi berkas bukan UTF-8 valid.") from None

        if len(payload) > MAX_FILE_SIZE:
            raise WriterError("Isi berkas melebihi batas 2 MB.")

        digest = hashlib.sha256(payload).hexdigest()

        try:
            target = self.guard.resolve(
                path,
                must_exist=False,
                allow_root=False,
            )
        except PathGuardError as exc:
            raise WriterError(str(exc)) from None

        try:
            lock = self.locks.acquire(target_id.strip(), str(target))
        except TargetLockError as exc:
            raise WriterError(str(exc)) from None

        created = False
        succeeded = False
        descriptor = -1

        try:
            self.locks.check(target_id.strip(), str(target))

            if cancellation is not None:
                cancellation.check()

            try:
                relative_path = str(target.relative_to(self.guard.root))
            except ValueError:
                relative_path = target.name

            # Catat intent sebelum membuat file. Bila pencatatan gagal,
            # penulisan belum dimulai dan tidak ada rollback yang diperlukan.
            self._record(
                "writer_file_create_intent",
                target_id=target_id.strip(),
                relative_path=relative_path,
                bytes_written=len(payload),
                digest=digest,
                task_id=task_id,
            )

            # O_EXCL menjamin CREATE-only: target yang sudah ada ditolak
            # oleh kernel, bukan oleh pengecekan stat yang rentan TOCTOU.
            descriptor = self.guard.open_exclusive(target, mode=0o600)
            created = True

            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode):
                raise WriterError("Target bukan berkas regular.")

            self.guard.verify_descriptor(descriptor)
            self._write_payload(descriptor, payload, cancellation)
            os.fsync(descriptor)
            succeeded = True
        except FileExistsError:
            raise WriterError(
                "Berkas sudah ada. Writer hanya boleh membuat berkas baru."
            ) from None
        except PathGuardError as exc:
            raise WriterError(str(exc)) from None
        except TargetLockError as exc:
            raise WriterError(str(exc)) from None
        except OSError as exc:
            raise WriterError("Berkas tidak dapat dibuat.") from exc
        finally:
            if descriptor >= 0:
                try:
                    os.close(descriptor)
                except OSError:
                    pass

            # Kegagalan setelah descriptor dibuka meninggalkan berkas
            # parsial; hapus hanya berkas yang benar-benar dibuat Writer.
            if created and not succeeded:
                try:
                    target.unlink()
                except OSError:
                    pass

            try:
                self.locks.release(
                    lock,
                    target_id=target_id.strip(),
                    path=str(target),
                )
            except TargetLockError:
                pass

        try:
            relative_path = str(target.relative_to(self.guard.root))
        except ValueError:
            relative_path = target.name

        receipt = WriteReceipt(
            target_id=target_id.strip(),
            path=str(target),
            relative_path=relative_path,
            bytes_written=len(payload),
            sha256=digest,
            created_at=_now(),
        )

        try:
            self._record(
                "writer_file_created",
                target_id=receipt.target_id,
                relative_path=receipt.relative_path,
                bytes_written=receipt.bytes_written,
                digest=receipt.sha256,
                task_id=task_id,
            )
        except WriterError:
            # File telah tercipta dan tidak dihapus otomatis. Pesan eksplisit
            # mencegah pemanggil menganggap operasi tidak membuat perubahan.
            raise WriterError(
                "File sudah dibuat, tetapi audit completion gagal. "
                "Jangan ulangi dengan target berbeda; periksa audit sebelum "
                "melanjutkan."
            ) from None

        return receipt
