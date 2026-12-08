"""Pengelolaan siklus hidup tugas Agentic AI Zero.

TaskManager dapat berjalan di memori (default untuk library/test) atau
memakai :class:`runtime.persistence.PersistenceStore` untuk persistensi
setelah restart. Task yang sebelumnya aktif tidak pernah dipulihkan sebagai
sukses; status tidak pasti dipetakan ke ``interrupted`` atau
``recovery_required``.
"""

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import json
from typing import Any
from uuid import uuid4


MAX_QUEUE_SIZE = 100


class TaskStatus(str, Enum):
    PENDING = "pending"
    PLANNING = "planning"
    WAITING_APPROVAL = "waiting_approval"
    RUNNING = "running"
    CANCELLATION_PENDING = "cancellation_pending"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"
    RECOVERY_REQUIRED = "recovery_required"


TERMINAL_STATUSES = {
    TaskStatus.COMPLETED,
    TaskStatus.FAILED,
    TaskStatus.CANCELLED,
    TaskStatus.INTERRUPTED,
    TaskStatus.RECOVERY_REQUIRED,
}

# Status yang tidak pasti ketika proses berhenti dan harus dipulihkan.
RECOVERY_MAP = {
    TaskStatus.PLANNING: TaskStatus.RECOVERY_REQUIRED,
    TaskStatus.RUNNING: TaskStatus.INTERRUPTED,
    TaskStatus.WAITING_APPROVAL: TaskStatus.RECOVERY_REQUIRED,
    TaskStatus.CANCELLATION_PENDING: TaskStatus.INTERRUPTED,
}

ALLOWED_TRANSITIONS = {
    TaskStatus.PENDING: {
        TaskStatus.PLANNING,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.INTERRUPTED,
        TaskStatus.RECOVERY_REQUIRED,
    },
    TaskStatus.PLANNING: {
        TaskStatus.WAITING_APPROVAL,
        TaskStatus.RUNNING,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.CANCELLATION_PENDING,
        TaskStatus.INTERRUPTED,
        TaskStatus.RECOVERY_REQUIRED,
    },
    TaskStatus.WAITING_APPROVAL: {
        TaskStatus.RUNNING,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.CANCELLATION_PENDING,
        TaskStatus.INTERRUPTED,
        TaskStatus.RECOVERY_REQUIRED,
    },
    TaskStatus.RUNNING: {
        TaskStatus.WAITING_APPROVAL,
        TaskStatus.COMPLETED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.CANCELLATION_PENDING,
        TaskStatus.INTERRUPTED,
        TaskStatus.RECOVERY_REQUIRED,
    },
    TaskStatus.CANCELLATION_PENDING: {
        TaskStatus.CANCELLED,
        TaskStatus.FAILED,
        TaskStatus.INTERRUPTED,
        TaskStatus.RECOVERY_REQUIRED,
    },
    TaskStatus.INTERRUPTED: {
        TaskStatus.CANCELLED,
        TaskStatus.FAILED,
        TaskStatus.RECOVERY_REQUIRED,
    },
    TaskStatus.RECOVERY_REQUIRED: {
        TaskStatus.CANCELLED,
        TaskStatus.FAILED,
    },
}


class TaskError(ValueError):
    """Kesalahan pengelolaan tugas."""


@dataclass(slots=True)
class Task:
    description: str
    id: str = field(default_factory=lambda: str(uuid4()))
    status: TaskStatus = TaskStatus.PENDING
    created_at: str = field(default_factory=lambda: _now())
    updated_at: str = field(default_factory=lambda: _now())
    result: str | None = None
    parent_task_id: str | None = None
    attempts: int = 0
    max_retries: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    recovery_reason: str | None = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TaskManager:
    """Task Manager dengan dukungan parent task dan persistence opsional."""

    def __init__(self, store=None, *, recover: bool = True) -> None:
        self._tasks: dict[str, Task] = {}
        self._queue: deque[str] = deque()
        self._store = store

        if self._store is not None and recover:
            self._load_from_store()

    # ------------------------------------------------------------------
    # Persistence dan recovery
    # ------------------------------------------------------------------
    def _load_from_store(self) -> None:
        for row in self._store.load_tasks():
            try:
                status = TaskStatus(row["status"])
            except (ValueError, KeyError):
                status = TaskStatus.RECOVERY_REQUIRED

            try:
                metadata = json.loads(
                    row.get("metadata_json") or "{}"
                )
                if not isinstance(metadata, dict):
                    metadata = {}
            except (ValueError, TypeError):
                metadata = {}

            task = Task(
                description=row.get("description") or "[REDACTED]",
                id=row["task_id"],
                status=status,
                created_at=row.get("created_at") or _now(),
                updated_at=row.get("updated_at") or _now(),
                result=row.get("result"),
                parent_task_id=row.get("parent_task_id"),
                attempts=int(row.get("attempts") or 0),
                max_retries=int(row.get("max_retries") or 0),
                metadata=metadata,
                recovery_reason=row.get("recovery_reason"),
            )
            self._tasks[task.id] = task

        for task in self._tasks.values():
            if task.status in RECOVERY_MAP:
                previous = task.status
                task.status = RECOVERY_MAP[previous]
                task.recovery_reason = (
                    f"Proses berhenti saat status {previous.value}; "
                    "tidak dianggap berhasil."
                )
                task.updated_at = _now()
                self._store.save_task(task)
            elif task.status == TaskStatus.PENDING:
                # Task pending boleh diantrekan kembali, tetapi tidak
                # dieksekusi otomatis tanpa permintaan pengguna.
                if task.id not in self._queue:
                    self._queue.append(task.id)

    def recover(self) -> dict[str, int]:
        """Pulihkan task tidak pasti; idempoten dan tidak mengeksekusi tool."""
        counts: dict[str, int] = {}
        for task in self._tasks.values():
            if task.status not in RECOVERY_MAP:
                continue
            previous = task.status
            task.status = RECOVERY_MAP[previous]
            task.recovery_reason = (
                f"Recovery manual: status sebelumnya {previous.value}."
            )
            task.updated_at = _now()
            self._persist(task)
            counts[task.status.value] = counts.get(task.status.value, 0) + 1
        return counts

    def _persist(self, task: Task) -> None:
        if self._store is not None:
            self._store.save_task(task)

    # ------------------------------------------------------------------
    # API task
    # ------------------------------------------------------------------
    def create_task(
        self,
        description: str,
        *,
        parent_task_id: str | None = None,
        max_retries: int = 0,
        metadata: dict[str, Any] | None = None,
    ) -> Task:
        if not isinstance(description, str):
            raise TaskError("Deskripsi tugas harus berupa teks.")

        description = description.strip()

        if not description:
            raise TaskError("Deskripsi tugas tidak boleh kosong.")

        if len(description) > 10_000:
            raise TaskError("Deskripsi tugas terlalu panjang.")

        if parent_task_id is not None:
            if not isinstance(parent_task_id, str) or not parent_task_id:
                raise TaskError("Parent task ID tidak valid.")
            self.get_task(parent_task_id)

        if (
            not isinstance(max_retries, int)
            or isinstance(max_retries, bool)
            or not 0 <= max_retries <= 10
        ):
            raise TaskError("max_retries harus antara 0 dan 10.")

        task = Task(
            description=description,
            parent_task_id=parent_task_id,
            max_retries=max_retries,
            metadata=dict(metadata or {}),
        )
        self._tasks[task.id] = task
        self._persist(task)
        return task

    def get_task(self, task_id: str) -> Task:
        task = self._tasks.get(task_id)

        if task is None:
            raise TaskError("Tugas tidak ditemukan.")

        return task

    def transition(
        self,
        task_id: str,
        new_status: TaskStatus,
        result: str | None = None,
    ) -> Task:
        task = self.get_task(task_id)

        try:
            new_status = TaskStatus(new_status)
        except ValueError:
            raise TaskError("Status tugas tidak valid.") from None

        if new_status not in ALLOWED_TRANSITIONS.get(task.status, set()):
            raise TaskError(
                f"Transisi tidak diizinkan: "
                f"{task.status.value} -> {new_status.value}"
            )

        task.status = new_status
        task.updated_at = _now()

        if result is not None:
            task.result = result

        self._persist(task)
        return task

    def cancel_task(
        self,
        task_id: str,
        result: str | None = "Tugas dibatalkan.",
    ) -> Task:
        """Membatalkan task yang belum terminal; idempoten untuk cancelled."""
        task = self.get_task(task_id)

        if task.status == TaskStatus.CANCELLED:
            return task

        if task.status in TERMINAL_STATUSES:
            raise TaskError("Tugas sudah selesai dan tidak dapat dibatalkan.")

        return self.transition(task_id, TaskStatus.CANCELLED, result=result)

    def enqueue_task(self, task_id: str) -> Task:
        """Masukkan task PENDING ke antrean FIFO dengan batas ukuran."""
        task = self.get_task(task_id)

        if task.status != TaskStatus.PENDING:
            raise TaskError("Hanya task pending yang dapat diantrekan.")

        if task_id in self._queue:
            raise TaskError("Task sudah berada di antrean.")

        if len(self._queue) >= MAX_QUEUE_SIZE:
            raise TaskError("Antrean tugas penuh.")

        self._queue.append(task_id)
        return task

    def dequeue_task(self) -> Task | None:
        """Ambil task pending berikutnya; task batal dilewati."""
        while self._queue:
            task = self._tasks.get(self._queue.popleft())

            if task is not None and task.status == TaskStatus.PENDING:
                return task

        return None

    def queued_tasks(self) -> list[Task]:
        return [
            self._tasks[task_id]
            for task_id in self._queue
            if task_id in self._tasks
        ]

    def list_tasks(self) -> list[Task]:
        return list(self._tasks.values())
