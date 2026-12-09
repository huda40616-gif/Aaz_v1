"""Executor: satu-satunya jalur eksekusi tool untuk Multi-Agent.

Executor tidak memiliki shell, tidak memanggil registry secara langsung
tanpa Policy Engine, dan tidak dapat menyetujui permintaan approval.
"""

import hashlib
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
        self.runtime = runtime
        self.max_operations = max_operations
        self.max_result_bytes = max_result_bytes
        self._operations = 0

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

        if step.tool not in self.runtime.registry.list_tools():
            raise ExecutorError("Tool tidak terdaftar pada registry.")

        if self._operations >= self.max_operations:
            raise ExecutorError("Batas jumlah operasi Executor tercapai.")

        self._operations += 1

        prepared = self.runtime.prepare(
            "Executor: " + step.description,
            step.tool,
            dict(step.arguments),
        )

        return {
            "step_id": step.id,
            "tool": step.tool,
            "arguments": dict(step.arguments),
            "task_id": prepared["task_id"],
            "approval_id": prepared["approval_id"],
            "status": prepared["status"],
        }

    def complete(
        self,
        prepared: dict,
        cancellation: CancellationToken | None = None,
    ) -> ExecutionRecord:
        """Jalankan langkah yang tidak memerlukan approval."""
        if prepared.get("status") != "ready":
            raise ExecutorError(
                "Langkah belum siap dieksekusi atau masih menunggu approval."
            )

        task_id = prepared["task_id"]
        tool = prepared["tool"]
        arguments = prepared["arguments"]

        try:
            result = self.runtime.execute(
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

    def approve_and_complete(
        self,
        prepared: dict,
        approval_id: str,
        cancellation: CancellationToken | None = None,
    ) -> ExecutionRecord:
        """Setujui lalu jalankan langkah yang menunggu approval.

        Approval harus berasal dari pengguna. Executor tidak pernah membuat
        keputusan approval sendiri.
        """
        if prepared.get("status") != "waiting_approval":
            raise ExecutorError("Langkah tidak sedang menunggu approval.")

        expected = prepared.get("approval_id")

        if not isinstance(approval_id, str) or approval_id != expected:
            raise ExecutorError("ID approval tidak cocok dengan langkah.")

        if cancellation is not None:
            cancellation.check()

        task_id = prepared["task_id"]
        tool = prepared["tool"]
        arguments = prepared["arguments"]

        try:
            self.runtime.approve(approval_id)
            result = self.runtime.execute(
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

    def reject(
        self,
        prepared: dict,
        approval_id: str,
    ) -> None:
        """Tolak approval dan tandai subtask gagal tanpa eksekusi."""
        from runtime.task_manager import TaskStatus
        from security.approval import ApprovalStatus

        if prepared.get("status") != "waiting_approval":
            raise ExecutorError("Langkah tidak sedang menunggu approval.")
        if approval_id != prepared.get("approval_id"):
            raise ExecutorError("ID approval tidak cocok dengan langkah.")

        self.runtime.approvals.decide(approval_id, ApprovalStatus.REJECTED)
        self.runtime.tasks.transition(
            prepared["task_id"],
            TaskStatus.FAILED,
            result="Tindakan ditolak pengguna.",
        )
