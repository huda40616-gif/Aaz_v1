"""Executor: satu-satunya jalur eksekusi tool untuk Multi-Agent.

Executor tidak memiliki shell, tidak memanggil registry secara langsung
tanpa Policy Engine, dan tidak dapat menyetujui permintaan approval.
"""

import hashlib
import copy
from typing import Any

from agents.models import ExecutionRecord, PlanStep
from runtime.agent_runtime import AgentRuntime, AgentRuntimeError
from runtime.cancellation import (
    CancellationPending,
    CancellationRequested,
    CancellationToken,
)


READ_ONLY_TOOLS = {"read_file", "list_directory"}


class ExecutorError(ValueError):
    """Eksekusi ditolak oleh batas Executor atau runtime."""


def safe_result_summary(result: Any) -> str:
    """Ringkas hasil tanpa menyimpan isi file atau respons mentah."""
    if isinstance(result, str):
        digest = hashlib.sha256(result.encode("utf-8")).hexdigest()[:12]
        return f"text:{len(result)}:{digest}"
    if isinstance(result, (list, tuple, dict, set)):
        return f"{type(result).__name__}:{len(result)}"
    if result is None:
        return "none"
    return f"{type(result).__name__}:{str(result)[:64]}"


class Executor:
    """Menyiapkan dan menjalankan langkah rencana melalui AgentRuntime."""

    def __init__(
        self,
        runtime: AgentRuntime,
        *,
        max_operations: int = 10,
        max_result_bytes: int = 8_000,
    ) -> None:
        if not 1 <= max_operations <= 50:
            raise ValueError("max_operations Executor harus antara 1 dan 50.")
        if not 256 <= max_result_bytes <= 64 * 1024:
            raise ValueError("max_result_bytes Executor tidak valid.")
        # Keep only the three operations Executor is authorized to request.
        # This is an application-level capability boundary, not OS isolation.
        self._prepare_action = runtime.prepare
        self._execute_action = runtime.execute
        self._require_approved_action = runtime.require_approved_action
        self._list_tools = runtime.list_tools
        self.max_operations = max_operations
        self.max_result_bytes = max_result_bytes
        self._operations = 0
        self._prepared_snapshots: dict[str, dict[str, Any]] = {}
        self._consumed_tasks: set[str] = set()

    @property
    def operations(self) -> int:
        return self._operations

    def begin(
        self,
        step: PlanStep,
        cancellation: CancellationToken | None = None,
    ) -> dict:
        """Validasi dan siapkan langkah; tidak mengeksekusi tool."""
        if cancellation is not None:
            cancellation.check()

        if step.tool is None:
            raise ExecutorError("Langkah tanpa tool tidak dapat dieksekusi.")

        if step.tool not in self._list_tools():
            raise ExecutorError("Tool tidak terdaftar pada runtime.")

        if self._operations >= self.max_operations:
            raise ExecutorError("Batas jumlah operasi Executor tercapai.")

        prepared = self._prepare_action(
            "Executor: " + step.description,
            step.tool,
            dict(step.arguments),
        )

        prepared_action = {
            "step_id": step.id,
            "tool": step.tool,
            "arguments": copy.deepcopy(step.arguments),
            "task_id": prepared["task_id"],
            "approval_id": prepared["approval_id"],
            "status": prepared["status"],
        }
        self._prepared_snapshots[prepared_action["task_id"]] = copy.deepcopy(
            prepared_action
        )
        self._operations += 1
        return prepared_action

    def _validate_snapshot(self, prepared: dict[str, Any]) -> str:
        if not isinstance(prepared, dict):
            raise ExecutorError("Snapshot Executor tidak valid.")
        task_id = prepared.get("task_id")
        if not isinstance(task_id, str) or not task_id:
            raise ExecutorError("Task ID Executor tidak valid.")
        expected = self._prepared_snapshots.get(task_id)
        if expected is None or expected != prepared:
            raise ExecutorError(
                "Snapshot tindakan berubah atau bukan hasil Executor ini."
            )
        if task_id in self._consumed_tasks:
            raise ExecutorError("Tindakan Executor sudah pernah digunakan.")
        return task_id

    def validate_pending(
        self,
        prepared: dict[str, Any],
        approval_id: str,
    ) -> str:
        task_id = self._validate_snapshot(prepared)
        if (
            prepared.get("status") != "waiting_approval"
            or prepared.get("approval_id") != approval_id
        ):
            raise ExecutorError(
                "Approval tidak cocok dengan snapshot Executor."
            )
        return task_id

    def complete(
        self,
        prepared: dict,
        cancellation: CancellationToken | None = None,
    ) -> ExecutionRecord:
        """Jalankan langkah yang tidak memerlukan approval."""
        task_id = self._validate_snapshot(prepared)
        if prepared.get("status") != "ready":
            raise ExecutorError(
                "Langkah belum siap dieksekusi atau masih menunggu approval."
            )

        tool = prepared["tool"]
        arguments = prepared["arguments"]
        self._consumed_tasks.add(task_id)

        try:
            result = self._execute_action(
                task_id,
                tool,
                arguments,
                cancellation=cancellation,
            )
        except CancellationPending:
            return ExecutionRecord(
                step_id=prepared["step_id"],
                status="cancellation_pending",
                tool=tool,
                subtask_id=task_id,
                error="CancellationPending",
            )
        except CancellationRequested:
            return ExecutionRecord(
                step_id=prepared["step_id"],
                status="cancelled",
                tool=tool,
                subtask_id=task_id,
                error="CancellationRequested",
            )
        except Exception as exc:
            return ExecutionRecord(
                step_id=prepared["step_id"],
                status="failed",
                tool=tool,
                subtask_id=task_id,
                error=type(exc).__name__,
            )

        summary = safe_result_summary(result)

        if len(summary.encode("utf-8")) > self.max_result_bytes:
            summary = summary[: self.max_result_bytes] + "[TRUNCATED]"

        return ExecutionRecord(
            step_id=prepared["step_id"],
            status="completed",
            tool=tool,
            subtask_id=task_id,
            result_summary=summary,
        )

    def forget_pending(self, prepared: dict[str, Any]) -> None:
        """Discard the local snapshot after Runtime records rejection/cancel."""
        task_id = self._validate_snapshot(prepared)
        if prepared.get("status") != "waiting_approval":
            raise ExecutorError("Hanya snapshot pending dapat dibuang.")
        self._consumed_tasks.add(task_id)

    def complete_approved(
        self,
        prepared: dict,
        approval_id: str,
        cancellation: CancellationToken | None = None,
    ) -> ExecutionRecord:
        """Execute an already-approved step; Executor never grants approval."""
        if not isinstance(approval_id, str):
            raise ExecutorError("ID approval tidak valid.")
        task_id = self.validate_pending(prepared, approval_id)
        if prepared.get("task_id") is None or not isinstance(
            prepared.get("arguments"), dict
        ):
            raise ExecutorError("Snapshot tindakan yang disetujui tidak valid.")

        tool = prepared["tool"]
        arguments = prepared["arguments"]
        try:
            self._require_approved_action(task_id, approval_id)
        except AgentRuntimeError as exc:
            raise ExecutorError(
                "Runtime belum mencatat persetujuan untuk tindakan ini."
            ) from exc
        self._consumed_tasks.add(task_id)

        try:
            result = self._execute_action(
                task_id,
                tool,
                arguments,
                approval_id=approval_id,
                cancellation=cancellation,
            )
        except CancellationPending:
            return ExecutionRecord(
                step_id=prepared["step_id"],
                status="cancellation_pending",
                tool=tool,
                subtask_id=task_id,
                approval_id=approval_id,
                error="CancellationPending",
            )
        except CancellationRequested:
            return ExecutionRecord(
                step_id=prepared["step_id"],
                status="cancelled",
                tool=tool,
                subtask_id=task_id,
                approval_id=approval_id,
                error="CancellationRequested",
            )
        except Exception as exc:
            return ExecutionRecord(
                step_id=prepared["step_id"],
                status="failed",
                tool=tool,
                subtask_id=task_id,
                approval_id=approval_id,
                error=type(exc).__name__,
            )

        summary = safe_result_summary(result)
        if len(summary.encode("utf-8")) > self.max_result_bytes:
            summary = summary[: self.max_result_bytes] + "[TRUNCATED]"

        return ExecutionRecord(
            step_id=prepared["step_id"],
            status="completed",
            tool=tool,
            subtask_id=task_id,
            approval_id=approval_id,
            result_summary=summary,
        )
