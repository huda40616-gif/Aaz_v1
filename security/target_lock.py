"""Target ID Lock Agentic AI Zero.

Satu operasi hanya boleh memiliki satu target aktif. Setiap target diikat ke
``target_id`` unik dan path kanonik. Upaya mengganti path untuk ``target_id``
yang sama (target substitution) ditolak. Lock harus diperiksa sebelum operasi
dan dilepas dengan aman setelah operasi selesai.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Iterator
from uuid import uuid4


class TargetLockError(ValueError):
    """Kesalahan Target ID Lock."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class TargetLock:
    """Satu ikatan target aktif."""

    target_id: str
    path: str
    operation_id: str
    created_at: str = field(default_factory=_now)
    released_at: str | None = None

    @property
    def released(self) -> bool:
        return self.released_at is not None


class TargetLockRegistry:
    """Registry lock proses-lokal dengan satu target aktif pada satu waktu."""

    def __init__(self) -> None:
        self._mutex = RLock()
        self._active: TargetLock | None = None
        self._bindings: dict[str, str] = {}
        self._history: list[TargetLock] = []

    # ------------------------------------------------------------------
    # Utilitas
    # ------------------------------------------------------------------
    @staticmethod
    def canonicalize(path: str) -> str:
        if not isinstance(path, str) or not path.strip():
            raise TargetLockError("Path target tidak valid.")

        if "\x00" in path or len(path) > 4096:
            raise TargetLockError("Path target tidak valid.")

        try:
            return str(
                Path(path).expanduser().resolve(strict=False)
            )
        except (OSError, RuntimeError):
            raise TargetLockError(
                "Path target tidak dapat diresolusikan."
            ) from None

    @property
    def active(self) -> TargetLock | None:
        with self._mutex:
            return self._active

    @property
    def is_locked(self) -> bool:
        with self._mutex:
            return self._active is not None

    @property
    def history(self) -> list[TargetLock]:
        with self._mutex:
            return list(self._history)

    # ------------------------------------------------------------------
    # Acquire / check / release
    # ------------------------------------------------------------------
    def acquire(
        self,
        target_id: str,
        path: str,
        *,
        operation_id: str | None = None,
    ) -> TargetLock:
        if (
            not isinstance(target_id, str)
            or not target_id.strip()
            or len(target_id) > 200
        ):
            raise TargetLockError("Target ID tidak valid.")

        target_id = target_id.strip()
        canonical = self.canonicalize(path)

        if (
            operation_id is not None
            and (
                not isinstance(operation_id, str)
                or not operation_id
                or len(operation_id) > 200
            )
        ):
            raise TargetLockError("Operation ID tidak valid.")

        with self._mutex:
            bound = self._bindings.get(target_id)

            if bound is not None and bound != canonical:
                raise TargetLockError(
                    "Target substitution terdeteksi: target ID sudah "
                    "terikat ke path lain."
                )

            if self._active is not None:
                raise TargetLockError(
                    "Sudah ada target aktif. Satu target per operasi."
                )

            lock = TargetLock(
                target_id=target_id,
                path=canonical,
                operation_id=operation_id or uuid4().hex,
            )
            self._bindings[target_id] = canonical
            self._active = lock
            self._history.append(lock)
            return lock

    def check(self, target_id: str, path: str) -> None:
        """Pastikan lock aktif cocok; gagal menutup operasi."""

        canonical = self.canonicalize(path)

        with self._mutex:
            if self._active is None:
                raise TargetLockError("Tidak ada target aktif.")

            if self._active.target_id != target_id:
                raise TargetLockError(
                    "Target ID tidak cocok dengan lock aktif."
                )

            if self._active.path != canonical:
                raise TargetLockError(
                    "Path target berubah dari target yang dikunci."
                )

    def release(
        self,
        lock: TargetLock,
        *,
        target_id: str | None = None,
        path: str | None = None,
    ) -> TargetLock:
        if not isinstance(lock, TargetLock):
            raise TargetLockError("Lock tidak valid.")

        with self._mutex:
            if lock.released:
                return lock

            if self._active is not lock:
                raise TargetLockError(
                    "Lock bukan target aktif saat ini."
                )

            if target_id is not None and lock.target_id != target_id:
                raise TargetLockError("Target ID tidak cocok saat release.")

            if path is not None and lock.path != self.canonicalize(path):
                raise TargetLockError("Path tidak cocok saat release.")

            lock.released_at = _now()
            self._active = None
            return lock

    @contextmanager
    def hold(
        self,
        target_id: str,
        path: str,
        *,
        operation_id: str | None = None,
    ) -> Iterator[TargetLock]:
        lock = self.acquire(
            target_id,
            path,
            operation_id=operation_id,
        )
        try:
            yield lock
        finally:
            if not lock.released:
                try:
                    self.release(lock)
                except TargetLockError:
                    pass
