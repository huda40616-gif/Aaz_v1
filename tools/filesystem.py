"""Tool baca/list filesystem; mutasi langsung dinonaktifkan demi Writer."""

import os
import stat
from pathlib import Path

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

    def write_file(
        self,
        path: str,
        content: str,
        cancellation: CancellationToken | None = None,
    ) -> Path:
        raise FileToolError(
            "Penulisan langsung dinonaktifkan; gunakan Writer melalui "
            "AgentRuntime."
        )

    def edit_file(
        self,
        path: str,
        old_text: str,
        new_text: str,
        replace_all: bool = False,
        cancellation: CancellationToken | None = None,
    ) -> Path:
        raise FileToolError(
            "Pengeditan langsung dinonaktifkan; gunakan jalur perubahan "
            "yang disetujui Owner."
        )

    def create_directory(
        self,
        path: str,
        cancellation: CancellationToken | None = None,
    ) -> Path:
        raise FileToolError(
            "Pembuatan direktori langsung dinonaktifkan."
        )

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
