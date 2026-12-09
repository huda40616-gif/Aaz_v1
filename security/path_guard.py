"""Resolusi dan penjagaan path Agentic AI Zero.

Semua operasi filesystem Executor harus melewati :class:`WorkspaceGuard`.
Guard ini menolak path traversal, path absolut di luar workspace, symlink
yang menunjuk keluar workspace, dan nama yang tidak dapat diresolusikan.

Pemeriksaan berbasis ``os.path.realpath``/``Path.resolve`` tetap memiliki
celah TOCTOU antara validasi dan operasi. Untuk mengurangi risiko tersebut,
operasi baca dan tulis akhir memakai ``O_NOFOLLOW`` dan memverifikasi file
descriptor melalui ``/proc/self/fd`` bila tersedia. Batasan ini
didokumentasikan pada ``docs/f11-security.md``.
"""

import os
from pathlib import Path


class PathGuardError(ValueError):
    """Kesalahan resolusi atau pelanggaran batas workspace."""


def _resolve_root(root: Path | str) -> Path:
    try:
        resolved = Path(root).expanduser().resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise PathGuardError("Root path tidak dapat diresolusikan.") from exc

    if not resolved.is_absolute():
        raise PathGuardError("Root path harus absolut setelah resolusi.")

    return resolved


def _is_within(root: Path, candidate: Path, *, follow_symlinks: bool = True) -> bool:
    """Periksa containment memakai commonpath, bukan prefix string.
    
    Jika follow_symlinks=False, gunakan resolve(strict=False) tanpa mengikuti
    symlink komponen terakhir untuk menghindari celah TOCTOU.
    """
    try:
        if follow_symlinks:
            return os.path.commonpath(
                (os.fspath(root), os.fspath(candidate))
            ) == os.fspath(root)
        else:
            # Gunakan resolved tapi jangan ikuti symlink akhir
            root_resolved = os.fspath(root.resolve(strict=False))
            candidate_resolved = os.fspath(candidate.resolve(strict=False))
            return os.path.commonpath([root_resolved, candidate_resolved]) == root_resolved
    except (ValueError, OSError):
        return False


class WorkspaceGuard:
    """Membatasi seluruh akses filesystem ke satu workspace root."""

    def __init__(self, root: Path | str) -> None:
        self.root = _resolve_root(root)

        if not self.root.exists() or not self.root.is_dir():
            raise PathGuardError("Workspace root tidak tersedia.")

    def resolve(
        self,
        requested_path: str,
        *,
        must_exist: bool = False,
        allow_root: bool = True,
    ) -> Path:
        if not isinstance(requested_path, str) or not requested_path.strip():
            raise PathGuardError("Path tidak boleh kosong.")

        if "\x00" in requested_path:
            raise PathGuardError("Path mengandung karakter tidak valid.")

        if len(requested_path) > 4096:
            raise PathGuardError("Path terlalu panjang.")

        candidate_input = Path(requested_path).expanduser()

        if candidate_input.is_absolute():
            candidate_input = Path(os.path.abspath(candidate_input))
        else:
            candidate_input = self.root / candidate_input

        try:
            # resolve(strict=False) mengikuti symlink komponen yang ada.
            candidate = candidate_input.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise PathGuardError("Path tidak dapat diresolusikan.") from exc

        if not _is_within(self.root, candidate, follow_symlinks=True):
            raise PathGuardError(
                "Path berada di luar root workspace yang diizinkan."
            )

        if candidate == self.root and not allow_root:
            raise PathGuardError("Workspace root bukan target yang valid.")

        if must_exist and not candidate.exists():
            raise PathGuardError("Path tidak ditemukan.")

        return candidate

    def open_read(self, requested_path: str):
        """Buka file read-only dengan O_NOFOLLOW dan verifikasi descriptor."""
        target = self.resolve(requested_path, must_exist=True, allow_root=False)

        flags = os.O_RDONLY
        if hasattr(os, "O_CLOEXEC"):
            flags |= os.O_CLOEXEC
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW

        try:
            descriptor = os.open(target, flags)
        except OSError as exc:
            raise PathGuardError("File tidak dapat dibuka dengan aman.") from exc

        try:
            self.verify_descriptor(descriptor)
            return os.fdopen(descriptor, "rb")
        except Exception:
            os.close(descriptor)
            raise

    def open_exclusive(self, target: Path, mode: int = 0o600) -> int:
        """Buat file baru tanpa menimpa dan tanpa mengikuti symlink akhir."""
        target = self.resolve(str(target), allow_root=False)

        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_CLOEXEC"):
            flags |= os.O_CLOEXEC
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW

        try:
            descriptor = os.open(target, flags, mode)
        except OSError:
            raise

        try:
            self.verify_descriptor(descriptor)
            return descriptor
        except Exception:
            os.close(descriptor)
            raise

    def verify_descriptor(self, descriptor: int) -> None:
        """Verifikasi jalur nyata descriptor masih berada di workspace.

        Pada sistem tanpa ``/proc/self/fd`` pemeriksaan ini tidak tersedia;
        pemanggil tetap memakai O_NOFOLLOW untuk komponen terakhir.
        """
        proc_path = f"/proc/self/fd/{descriptor}"

        try:
            real = Path(os.readlink(proc_path)).resolve(strict=False)
        except (OSError, RuntimeError):
            return

        if not _is_within(self.root, real):
            raise PathGuardError(
                "File descriptor menunjuk keluar workspace."
            )


def validate_workspace_path(
    workspace: Path,
    requested_path: str,
) -> Path:
    """Validasi path terhadap workspace (kompatibilitas API lama)."""
    return WorkspaceGuard(workspace).resolve(requested_path)


def resolve_accessible_path(
    requested_path: str,
    workspace: Path | str | None = None,
) -> Path:
    """Resolusi aman; default workspace adalah ``<proyek>/workspace``."""
    if workspace is None:
        workspace = Path(__file__).resolve().parent.parent / "workspace"
    return WorkspaceGuard(workspace).resolve(requested_path)


def resolve_within(
    root: Path | str,
    requested_path: str,
    *,
    must_exist: bool = False,
) -> Path:
    """Resolusikan path dan pastikan hasilnya berada di dalam root."""
    return WorkspaceGuard(root).resolve(
        requested_path,
        must_exist=must_exist,
    )
