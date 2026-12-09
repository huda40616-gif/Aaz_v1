"""File tools dengan isolasi workspace, backup, dan cancellation kooperatif."""

import os
import stat
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from runtime.cancellation import CancellationToken
from security.path_guard import PathGuardError, WorkspaceGuard


MAX_FILE_SIZE = 2 * 1024 * 1024
CHUNK_SIZE = 64 * 1024


class FileToolError(ValueError):
    """Kesalahan operasi file."""


def _default_workspace() -> Path:
    return Path(__file__).resolve().parent.parent / "workspace"


class FileSystemTools:
    """Mengelola file hanya di dalam workspace yang dikonfigurasi."""

    def __init__(self, workspace: Path | str | None = None) -> None:
        root = Path(workspace) if workspace is not None else _default_workspace()

        if not root.exists():
            root.mkdir(parents=True, exist_ok=True)

        try:
            self.guard = WorkspaceGuard(root)
        except PathGuardError as exc:
            raise FileToolError(str(exc)) from None

    @property
    def workspace(self) -> Path:
        return self.guard.root

    @staticmethod
    def _check(cancellation: CancellationToken | None) -> None:
        if cancellation is not None:
            cancellation.check()

    def _resolve(self, path: str) -> Path:
        try:
            return self.guard.resolve(path)
        except PathGuardError as exc:
            raise FileToolError(str(exc)) from None

    def read_file(
        self,
        path: str,
        cancellation: CancellationToken | None = None,
    ) -> str:
        self._check(cancellation)
        target = self._resolve(path)

        try:
            with self.guard.open_read(str(target)) as file:
                info = os.fstat(file.fileno())
                if not stat.S_ISREG(info.st_mode):
                    raise FileToolError("Target bukan file regular.")

                if info.st_size > MAX_FILE_SIZE:
                    raise FileToolError("File melebihi batas baca 2 MB.")

                chunks: list[bytes] = []
                remaining = MAX_FILE_SIZE + 1

                while remaining > 0:
                    self._check(cancellation)
                    chunk = file.read(min(CHUNK_SIZE, remaining))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    remaining -= len(chunk)

                data = b"".join(chunks)
        except FileToolError:
            raise
        except PathGuardError as exc:
            raise FileToolError(str(exc)) from None
        except OSError as exc:
            raise FileToolError("File tidak dapat dibaca.") from exc

        self._check(cancellation)

        if len(data) > MAX_FILE_SIZE:
            raise FileToolError("File melebihi batas baca 2 MB.")

        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            raise FileToolError("File bukan teks UTF-8.") from None

    @staticmethod
    def _write_payload(
        descriptor: int,
        payload: bytes,
        cancellation: CancellationToken | None,
    ) -> None:
        offset = 0
        while offset < len(payload):
            FileSystemTools._check(cancellation)
            written = os.write(descriptor, payload[offset : offset + CHUNK_SIZE])
            if written <= 0:
                raise OSError("Penulisan file tidak lengkap.")
            offset += written

    def _write_exclusive(
        self,
        path: Path,
        payload: bytes,
        mode: int = 0o600,
        cancellation: CancellationToken | None = None,
    ) -> None:
        """Membuat file baru tanpa menimpa file yang sudah ada."""
        self._check(cancellation)
        descriptor = self.guard.open_exclusive(path, mode=mode)

        try:
            self._write_payload(descriptor, payload, cancellation)
            os.fsync(descriptor)
            self._check(cancellation)
        except Exception:
            try:
                os.close(descriptor)
            except OSError:
                pass
            try:
                path.unlink()
            except OSError:
                pass
            raise
        else:
            os.close(descriptor)

    def write_file(
        self,
        path: str,
        content: str,
        cancellation: CancellationToken | None = None,
    ) -> Path:
        self._check(cancellation)
        target = self._resolve(path)

        if not isinstance(content, str):
            raise FileToolError("Isi file harus berupa teks.")

        try:
            payload = content.encode("utf-8")
        except UnicodeEncodeError:
            raise FileToolError("Isi file bukan UTF-8 valid.") from None

        if len(payload) > MAX_FILE_SIZE:
            raise FileToolError("Isi file melebihi batas 2 MB.")

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            self._check(cancellation)
            self._write_exclusive(
                target,
                payload,
                cancellation=cancellation,
            )
            return target
        except FileExistsError:
            raise FileToolError(
                "File sudah ada. write_file tidak boleh menimpa. "
                "Gunakan edit_file untuk perubahan yang disengaja."
            ) from None
        except PathGuardError as exc:
            raise FileToolError(str(exc)) from None
        except OSError as exc:
            raise FileToolError("File tidak dapat dibuat.") from exc

    def edit_file(
        self,
        path: str,
        old_text: str,
        new_text: str,
        replace_all: bool = False,
        cancellation: CancellationToken | None = None,
    ) -> Path:
        self._check(cancellation)
        target = self._resolve(path)

        if not isinstance(old_text, str) or not old_text:
            raise FileToolError("Teks yang dicari tidak boleh kosong.")

        if not isinstance(new_text, str):
            raise FileToolError("Teks pengganti harus berupa teks.")

        try:
            with self.guard.open_read(str(target)) as file:
                original_bytes = file.read(MAX_FILE_SIZE + 1)
        except PathGuardError as exc:
            raise FileToolError(str(exc)) from None
        except OSError as exc:
            raise FileToolError("File tidak dapat dibaca.") from exc

        self._check(cancellation)

        if len(original_bytes) > MAX_FILE_SIZE:
            raise FileToolError("File melebihi batas baca 2 MB.")

        try:
            original = original_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raise FileToolError("File bukan teks UTF-8.") from None

        if old_text not in original:
            raise FileToolError("Teks yang dicari tidak ditemukan.")

        updated = (
            original.replace(old_text, new_text)
            if replace_all
            else original.replace(old_text, new_text, 1)
        )

        try:
            payload = updated.encode("utf-8")
        except UnicodeEncodeError:
            raise FileToolError("Hasil perubahan bukan UTF-8 valid.") from None

        if len(payload) > MAX_FILE_SIZE:
            raise FileToolError("Hasil perubahan melebihi batas 2 MB.")

        backup = None
        temporary = None

        try:
            stamp = datetime.now(timezone.utc).strftime(
                "%Y%m%dT%H%M%S%fZ"
            )
            backup = target.with_name(
                f".{target.name}.aaz-backup-{stamp}-{uuid4().hex}.bak"
            )

            self._check(cancellation)
            # Backup harus selesai sebelum file asli diubah.
            self._write_exclusive(
                backup,
                original_bytes,
                mode=0o600,
                cancellation=cancellation,
            )

            # Deteksi perubahan yang terjadi setelah pembacaan awal.
            self._check(cancellation)
            try:
                with self.guard.open_read(str(target)) as file:
                    current = file.read(MAX_FILE_SIZE + 1)
            except (PathGuardError, OSError):
                current = None

            if current != original_bytes:
                raise FileToolError(
                    f"File berubah selama proses. Tidak ditimpa. "
                    f"Backup: {backup}"
                )

            original_mode = stat.S_IMODE(target.stat().st_mode)

            descriptor, temporary_name = tempfile.mkstemp(
                prefix=f".{target.name}.aaz-",
                suffix=".tmp",
                dir=str(target.parent),
            )
            temporary = Path(temporary_name)

            try:
                self.guard.verify_descriptor(descriptor)
                self._write_payload(descriptor, payload, cancellation)
                os.fsync(descriptor)
            finally:
                os.close(descriptor)

            os.chmod(temporary, original_mode)

            # Pemeriksaan ulang sebelum penggantian atomik.
            self._check(cancellation)
            try:
                with self.guard.open_read(str(target)) as file:
                    current = file.read(MAX_FILE_SIZE + 1)
            except (PathGuardError, OSError):
                current = None

            if current != original_bytes:
                raise FileToolError(
                    f"File berubah sebelum penggantian. "
                    f"Backup: {backup}"
                )

            # os.replace menimpa direktori entry; symlink akhir tidak diikuti.
            os.replace(temporary, target)
            temporary = None
            return target

        except FileToolError:
            raise
        except PathGuardError as exc:
            raise FileToolError(str(exc)) from None
        except OSError as exc:
            raise FileToolError(
                "Perubahan dibatalkan karena backup atau penulisan gagal. "
                "Jika backup sudah terbentuk, backup dipertahankan."
            ) from exc
        finally:
            if temporary is not None:
                try:
                    temporary.unlink()
                except OSError:
                    pass

    def create_directory(
        self,
        path: str,
        cancellation: CancellationToken | None = None,
    ) -> Path:
        self._check(cancellation)
        target = self._resolve(path)

        try:
            target.mkdir(parents=True, exist_ok=True)
            self._check(cancellation)
            return target
        except PathGuardError as exc:
            raise FileToolError(str(exc)) from None
        except OSError as exc:
            raise FileToolError("Folder tidak dapat dibuat.") from exc

    def list_directory(
        self,
        path: str = ".",
        cancellation: CancellationToken | None = None,
    ) -> list[dict]:
        self._check(cancellation)
        target = self._resolve(path)

        if not target.exists() or not target.is_dir():
            raise FileToolError("Folder tidak ditemukan.")

        try:
            entries = []
            for item in sorted(target.iterdir(), key=lambda entry: entry.name.lower()):
                self._check(cancellation)
                if item.is_symlink():
                    item_type = "symlink"
                elif item.is_dir():
                    item_type = "directory"
                else:
                    item_type = "file"
                entries.append(
                    {
                        "name": item.name,
                        "path": str(item.relative_to(self.guard.root)),
                        "type": item_type,
                    }
                )
            return entries
        except OSError as exc:
            raise FileToolError("Isi folder tidak dapat dibaca.") from exc
