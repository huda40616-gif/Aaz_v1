"""Token pembatalan kooperatif dan deadline eksekusi tool.

Thread Python tidak dapat dihentikan paksa. Modul ini menyediakan token yang
diperiksa tool pada titik aman, sehingga status pembatalan mencerminkan
apakah tool benar-benar berhenti (acknowledged) atau masih berjalan
(``CancellationPending``). Tidak ada klaim penghentian paksa.
"""

import threading
import time
from enum import Enum
from typing import Any


class CancellationState(str, Enum):
    ACTIVE = "active"
    REQUESTED = "requested"
    ACKNOWLEDGED = "acknowledged"
    FAILED = "failed"
    COMPLETED = "completed"


class CancellationRequested(Exception):
    """Tool mengamati permintaan pembatalan dan berhenti secara kooperatif."""

    def __init__(self, reason: str = "cancelled") -> None:
        super().__init__("Eksekusi dibatalkan secara kooperatif.")
        self.reason = reason


class CancellationPending(Exception):
    """Permintaan pembatalan dikirim tetapi tool belum berhenti."""

    def __init__(self, reason: str = "cancelled") -> None:
        super().__init__(
            "Pembatalan diminta, tetapi tool belum mengonfirmasi berhenti."
        )
        self.reason = reason


class ExecutionTimeout(TimeoutError):
    """Deadline eksekusi terlampaui dan tool berhenti secara kooperatif."""


class ToolCancellationTimeout(ExecutionTimeout):
    """Deadline terlampaui dan tool belum berhenti."""


class CancellationToken:
    """Token thread-safe dengan deadline opsional."""

    def __init__(self, *, deadline: float | None = None) -> None:
        self._lock = threading.Lock()
        self._requested = False
        self._acknowledged = False
        self._failed = False
        self._completed = False
        self._reason: str | None = None
        self._deadline = deadline
        self.requested_at: float | None = None
        self.acknowledged_at: float | None = None

    @classmethod
    def with_timeout(cls, timeout_seconds: float | None) -> "CancellationToken":
        if timeout_seconds is None:
            return cls()
        if timeout_seconds <= 0:
            raise ValueError("Timeout harus lebih besar dari nol.")
        return cls(deadline=time.monotonic() + timeout_seconds)

    @property
    def deadline(self) -> float | None:
        return self._deadline

    def set_deadline(self, timeout_seconds: float) -> None:
        """Pasang deadline absolut relatif terhadap waktu sekarang."""
        if timeout_seconds <= 0:
            raise ValueError("Timeout harus lebih besar dari nol.")
        with self._lock:
            if self._deadline is None:
                self._deadline = time.monotonic() + timeout_seconds

    @property
    def requested(self) -> bool:
        with self._lock:
            return self._requested

    @property
    def acknowledged(self) -> bool:
        with self._lock:
            return self._acknowledged

    @property
    def failed(self) -> bool:
        with self._lock:
            return self._failed

    @property
    def completed(self) -> bool:
        with self._lock:
            return self._completed

    @property
    def reason(self) -> str | None:
        with self._lock:
            return self._reason

    @property
    def state(self) -> CancellationState:
        with self._lock:
            if self._failed:
                return CancellationState.FAILED
            if self._acknowledged:
                return CancellationState.ACKNOWLEDGED
            if self._requested:
                return CancellationState.REQUESTED
            if self._completed:
                return CancellationState.COMPLETED
            return CancellationState.ACTIVE

    def request(self, reason: str = "cancelled") -> bool:
        """Minta pembatalan; True jika permintaan baru dicatat."""
        with self._lock:
            if self._requested:
                return False
            self._requested = True
            self._reason = str(reason)[:100]
            self.requested_at = time.monotonic()
            return True

    def check(self) -> None:
        """Titik aman: angkat cancelling bila diminta atau deadline lewat."""
        with self._lock:
            expired = (
                self._deadline is not None
                and time.monotonic() >= self._deadline
            )
            if expired and not self._requested:
                self._requested = True
                self._reason = "deadline_exceeded"
                self.requested_at = time.monotonic()

            if not self._requested:
                return

            # Tool telah mengamati permintaan dan berhenti pada titik aman.
            self._acknowledged = True
            self.acknowledged_at = time.monotonic()
            reason = self._reason or "cancelled"

        raise CancellationRequested(reason)

    def acknowledge(self) -> None:
        with self._lock:
            self._acknowledged = True
            if self.acknowledged_at is None:
                self.acknowledged_at = time.monotonic()

    def mark_failed(self) -> None:
        with self._lock:
            self._failed = True

    def mark_completed(self) -> None:
        with self._lock:
            self._completed = True


def execute_with_token(
    fn,
    *,
    token: CancellationToken | None = None,
    timeout_seconds: float | None = None,
    grace_seconds: float = 0.25,
) -> Any:
    """Jalankan callable di worker daemon dengan token dan deadline.

    Jika deadline tercapai, token diminta berhenti. Bila worker masih hidup
    setelah grace period, :class:`CancellationPending` diangkat agar pemanggil
    tidak mengklaim tool sudah berhenti.
    """
    if token is None:
        token = CancellationToken.with_timeout(timeout_seconds)
    elif timeout_seconds is not None and token.deadline is None:
        token.set_deadline(timeout_seconds)

    if timeout_seconds is None and token.deadline is not None:
        timeout_seconds = max(0.0, token.deadline - time.monotonic())
    if timeout_seconds is None:
        timeout_seconds = 300.0

    if timeout_seconds <= 0:
        token.request("deadline_exceeded")
        raise ExecutionTimeout("Deadline eksekusi sudah terlampaui.")

    result: dict[str, Any] = {}

    def target() -> None:
        try:
            result["value"] = fn(token)
        except BaseException as exc:  # diteruskan ke thread pemanggil
            result["error"] = exc

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(timeout_seconds)

    if worker.is_alive():
        token.request("deadline_exceeded")
        worker.join(max(0.0, grace_seconds))

        if worker.is_alive():
            token.mark_failed()
            raise CancellationPending("deadline_exceeded")

        raise ExecutionTimeout("Deadline eksekusi tercapai.")

    if "error" in result:
        error = result["error"]

        # Deadline yang diakui secara kooperatif dipetakan ke timeout,
        # bukan ke pembatalan pengguna.
        if (
            isinstance(error, CancellationRequested)
            and token.reason == "deadline_exceeded"
        ):
            raise ExecutionTimeout("Deadline eksekusi tercapai.") from error

        raise error

    if token.requested and not token.acknowledged:
        # Callable selesai tepat setelah permintaan; hasil tetap dikembalikan
        # tetapi pemanggil dapat memeriksa status token.
        token.mark_completed()

    return result.get("value")
