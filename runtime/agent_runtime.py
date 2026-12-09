"""Mesin utama Agentic AI Zero."""

import hashlib
import json
from pathlib import Path
from typing import Any, Optional

from runtime.cancellation import (
    CancellationPending,
    CancellationRequested,
    CancellationToken,
    ExecutionTimeout,
    execute_with_token,
)
from runtime.persistence import PersistenceStore
from runtime.task_manager import TaskError, TaskManager, TaskStatus
from runtime.tool_registry import ToolRegistry, create_default_registry
from security.approval import (
    ApprovalManager,
    ApprovalStatus,
    ApprovalError,
)
from security.audit import AuditLogger
from runtime.llm_client import LLMClient
from security.policy import PolicyDecision, PolicyEngine
from security.json_parser import ActionJSONParser, JSONParserError


class AgentRuntimeError(ValueError):
    """Kesalahan Agent Runtime."""


class AgentRuntime:
    """Menghubungkan tugas, persetujuan, tool, dan audit."""

    def __init__(
        self,
        registry: ToolRegistry | None = None,
        audit_path: Path | None = None,
        llm_client: LLMClient | None = None,
        *,
        store: PersistenceStore | None = None,
        database: Path | str | None = None,
        workspace: Path | str | None = None,
        execution_timeout_seconds: int = 30,
    ) -> None:
        if store is not None and database is not None:
            raise AgentRuntimeError(
                "Gunakan store atau database, bukan keduanya."
            )

        if store is None and database is not None:
            store = PersistenceStore(database)

        self.store = store
        self.tasks = TaskManager(store)
        self.approvals = ApprovalManager(store)
        self.registry = registry or create_default_registry(workspace)
        self.policy = PolicyEngine()
        self.action_parser = ActionJSONParser(policy=self.policy)
        self._action_plans: dict[str, Any] = {}
        self.llm = llm_client or LLMClient()
        self.execution_timeout_seconds = execution_timeout_seconds

        if audit_path is None:
            audit_path = (
                Path(__file__).resolve().parent.parent
                / "logs"
                / "audit.jsonl"
            )

        self.audit = AuditLogger(audit_path)

        # approval_id -> informasi tindakan yang disiapkan
        self._prepared: dict[str, dict[str, Any]] = {}
        self._consumed: set[str] = set()

        if store is not None:
            self._restore_prepared()

    def _restore_prepared(self) -> None:
        """Pulihkan metadata approval tanpa argumen mentah.

        Argumen lengkap tidak disimpan ke database. Approval yang dipulihkan
        tidak dapat dieksekusi otomatis; eksekusi fail-closed dan memerlukan
        penyiapan ulang oleh pengguna.
        """
        consumed = {
            approval.id
            for approval in self.approvals.list_requests()
            if approval.consumed_at is not None
        }
        self._consumed.update(consumed)

        for row in self.store.load_prepared_actions():
            approval_id = row["approval_id"]
            if approval_id in self._consumed:
                continue
            self._prepared[approval_id] = {
                "task_id": row["task_id"],
                "tool": row["tool"],
                "arguments": None,
                "fingerprint": row["fingerprint"],
                "recovered": True,
            }

    def ask(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.2,
        max_tokens: int = 512,
        response_format: Optional[dict[str, Any]] = None,
    ):
        """Meminta jawaban AI melalui LLM Client.

        response_format opsional untuk constrained generation.
        Diteruskan ke LLMClient untuk dikirim ke provider.

        Ketika response_format adalah None, LLMClient akan tidak
        mengirim keyword response_format ke provider untuk mempertahankan
        kompatibilitas dengan provider lama.
        """

        try:
            kwargs: dict[str, Any] = {
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if response_format is not None:
                kwargs["response_format"] = response_format

            response = self.llm.complete(**kwargs)
        except Exception as exc:
            self.audit.record(
                "llm_request_failed",
                status="error",
                details={"error_type": type(exc).__name__},
            )
            raise

        self.audit.record(
            "llm_request_completed",
            status="success",
            details={
                "model": response.model or self.llm.model,
                "finish_reason": response.finish_reason,
            },
        )

        return response

    @staticmethod
    def _fingerprint(arguments: dict) -> str:
        encoded = json.dumps(
            arguments,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")

        return hashlib.sha256(encoded).hexdigest()

    def prepare(
        self,
        description: str,
        tool_name: str,
        arguments: dict,
    ) -> dict:
        """Memeriksa kebijakan dan menyiapkan persetujuan."""

        policy = self.policy.evaluate(
            tool_name,
            arguments,
            self.registry.list_tools(),
        )

        if policy.decision == PolicyDecision.DENY:
            self.audit.record(
                "policy_denied",
                status="warning",
                details={
                    "tool": str(tool_name)[:100],
                    "reason": policy.reason,
                },
            )
            raise AgentRuntimeError(
                f"Tindakan ditolak Policy Engine: {policy.reason}"
            )

        fingerprint = self._fingerprint(arguments)
        task = self.tasks.create_task(description)
        self.tasks.transition(task.id, TaskStatus.PLANNING)

        result = {
            "task_id": task.id,
            "tool": tool_name,
            "status": "ready",
            "approval_id": None,
        }

        if policy.decision == PolicyDecision.REQUIRE_APPROVAL:
            approval = self.approvals.request(
                action=tool_name,
                reason=fingerprint,
                task_id=task.id,
                tool=tool_name,
                fingerprint=fingerprint,
            )

            self._prepared[approval.id] = {
                "task_id": task.id,
                "tool": tool_name,
                "arguments": json.loads(
                    json.dumps(arguments, ensure_ascii=False)
                ),
                "fingerprint": fingerprint,
            }

            if self.store is not None:
                self.store.save_prepared_action(
                    approval.id,
                    task.id,
                    tool_name,
                    arguments,
                    fingerprint,
                )

            self.tasks.transition(
                task.id,
                TaskStatus.WAITING_APPROVAL,
            )

            result["status"] = "waiting_approval"
            result["approval_id"] = approval.id

            self.audit.record(
                "approval_requested",
                task_id=task.id,
                status="warning",
                details={
                    "tool": tool_name,
                    "approval_id": approval.id,
                },
            )
        else:
            self.audit.record(
                "task_prepared",
                task_id=task.id,
                details={
                    "tool": tool_name,
                    "policy_decision": policy.decision.value,
                },
            )

        return result

    def prepare_from_json(
        self,
        description: str,
        raw_action: str,
    ) -> dict:
        """Memvalidasi JSON AI dan menyimpan rencana tindakan."""

        try:
            action = self.action_parser.parse(
                raw_action,
                self.registry.list_tools(),
            )
        except JSONParserError as exc:
            self.audit.record(
                "action_json_rejected",
                status="warning",
                details={"error_type": type(exc).__name__},
            )
            raise AgentRuntimeError(
                f"Rencana tindakan AI ditolak: {exc}"
            ) from None

        prepared = self.prepare(
            description,
            action.tool,
            action.arguments,
        )

        self._action_plans[prepared["task_id"]] = action
        return prepared

    def get_prepared_action(self, task_id: str) -> dict:
        """Mengambil salinan rencana tindakan untuk pratinjau persetujuan."""

        action = self._action_plans.get(task_id)

        if action is not None:
            return {
                "tool": action.tool,
                "arguments": json.loads(
                    json.dumps(action.arguments, ensure_ascii=False)
                ),
            }

        for prepared in self._prepared.values():
            if prepared["task_id"] != task_id:
                continue

            arguments = prepared.get("arguments")

            if arguments is None:
                raise AgentRuntimeError(
                    "Argumen approval tidak tersedia setelah restart; "
                    "siapkan ulang tindakan."
                )

            return {
                "tool": prepared["tool"],
                "arguments": json.loads(
                    json.dumps(arguments, ensure_ascii=False)
                ),
            }

        raise AgentRuntimeError(
            "Rencana tindakan tidak ditemukan."
        )

    def execute_prepared(
        self,
        task_id: str,
        approval_id: str | None = None,
        *,
        cancellation: CancellationToken | None = None,
    ) -> Any:
        """Menjalankan rencana JSON yang tersimpan di runtime."""

        action = self._action_plans.get(task_id)

        if action is None:
            raise AgentRuntimeError(
                "Rencana tindakan tidak ditemukan."
            )

        return self.execute(
            task_id,
            action.tool,
            action.arguments,
            approval_id=approval_id,
            cancellation=cancellation,
        )

    def approve(self, approval_id: str) -> None:
        """Mencatat persetujuan tindakan yang sudah disiapkan."""

        if approval_id not in self._prepared:
            raise AgentRuntimeError("Permintaan tidak dikenal.")

        self.approvals.decide(
            approval_id,
            ApprovalStatus.APPROVED,
        )

        task_id = self._prepared[approval_id]["task_id"]

        self.audit.record(
            "approval_granted",
            task_id=task_id,
            status="info",
            details={"approval_id": approval_id},
        )

    @staticmethod
    def _can_transition(task, target: TaskStatus) -> bool:
        from runtime.task_manager import ALLOWED_TRANSITIONS

        return target in ALLOWED_TRANSITIONS.get(task.status, set())

    def execute(
        self,
        task_id: str,
        tool_name: str,
        arguments: dict,
        approval_id: str | None = None,
        *,
        cancellation: CancellationToken | None = None,
        timeout_seconds: int | float | None = None,
    ) -> Any:
        """Menjalankan tool setelah pemeriksaan Policy Engine."""

        task = self.tasks.get_task(task_id)

        policy = self.policy.evaluate(
            tool_name,
            arguments,
            self.registry.list_tools(),
        )

        if policy.decision == PolicyDecision.DENY:
            self.audit.record(
                "policy_denied",
                task_id=task_id,
                status="warning",
                details={
                    "tool": str(tool_name)[:100],
                    "reason": policy.reason,
                },
            )
            raise AgentRuntimeError(
                f"Tindakan ditolak Policy Engine: {policy.reason}"
            )

        if task.status not in {
            TaskStatus.PLANNING,
            TaskStatus.WAITING_APPROVAL,
        }:
            raise AgentRuntimeError(
                "Status tugas tidak mengizinkan eksekusi."
            )

        if policy.decision == PolicyDecision.REQUIRE_APPROVAL:
            if not approval_id:
                raise AgentRuntimeError(
                    "Tindakan memerlukan persetujuan."
                )

            if approval_id in self._consumed:
                raise AgentRuntimeError(
                    "Persetujuan sudah pernah digunakan."
                )

            prepared = self._prepared.get(approval_id)

            if prepared is None or prepared.get("arguments") is None:
                raise AgentRuntimeError(
                    "Persetujuan tidak dapat dilanjutkan setelah restart; "
                    "siapkan ulang tindakan."
                )

            fingerprint = self._fingerprint(arguments)

            if (
                prepared["task_id"] != task_id
                or prepared["tool"] != tool_name
                or prepared["fingerprint"] != fingerprint
            ):
                raise AgentRuntimeError(
                    "Tool atau argumen berbeda dari permintaan persetujuan."
                )

            try:
                self.approvals.require_approved(approval_id)
            except ApprovalError as exc:
                raise AgentRuntimeError(str(exc)) from None

        elif approval_id is not None:
            raise AgentRuntimeError(
                "Persetujuan tidak diperlukan untuk tool baca."
            )

        if cancellation is None:
            cancellation = CancellationToken()

        if timeout_seconds is not None:
            cancellation.set_deadline(float(timeout_seconds))
        elif cancellation.deadline is None:
            cancellation.set_deadline(float(self.execution_timeout_seconds))

        try:
            cancellation.check()
        except CancellationRequested:
            self._transition_cancelled(task_id)
            self.audit.record(
                "tool_execution_cancelled",
                task_id=task_id,
                status="warning",
                details={"tool": tool_name, "phase": "before_start"},
            )
            raise

        self.tasks.transition(task_id, TaskStatus.RUNNING)

        if policy.decision == PolicyDecision.REQUIRE_APPROVAL:
            try:
                self.approvals.consume(approval_id)
            except ApprovalError as exc:
                self._transition_failed(task_id, "Persetujuan tidak valid.")
                raise AgentRuntimeError(str(exc)) from None
            self._consumed.add(approval_id)

        self.audit.record(
            "tool_execution_started",
            task_id=task_id,
            details={
                "tool": tool_name,
                "policy_decision": policy.decision.value,
            },
        )

        try:
            result = execute_with_token(
                lambda token: self.registry.call(
                    tool_name,
                    cancellation=token,
                    **arguments,
                ),
                token=cancellation,
                timeout_seconds=timeout_seconds,
            )
        except CancellationRequested as exc:
            cancellation.acknowledge()
            self._transition_cancelled(task_id, "Dibatalkan secara kooperatif.")
            self.audit.record(
                "tool_execution_cancelled",
                task_id=task_id,
                status="warning",
                details={
                    "tool": tool_name,
                    "reason": exc.reason,
                    "cancellation_state": cancellation.state.value,
                },
            )
            raise
        except CancellationPending as exc:
            cancellation.mark_failed()
            self._transition_cancellation_pending(task_id)
            self.audit.record(
                "tool_execution_cancellation_pending",
                task_id=task_id,
                status="error",
                details={
                    "tool": tool_name,
                    "reason": exc.reason,
                    "cancellation_state": cancellation.state.value,
                    "tool_still_running": True,
                },
            )
            raise
        except ExecutionTimeout as exc:
            self._transition_failed(task_id, "Eksekusi tool timeout.")
            self.audit.record(
                "tool_execution_timeout",
                task_id=task_id,
                status="error",
                details={
                    "tool": tool_name,
                    "acknowledged": cancellation.acknowledged,
                },
            )
            raise
        except Exception as exc:
            self._transition_failed(task_id, "Eksekusi tool gagal.")
            self.audit.record(
                "tool_execution_failed",
                task_id=task_id,
                status="error",
                details={
                    "tool": tool_name,
                    "error_type": type(exc).__name__,
                },
            )
            raise

        if cancellation.requested:
            self.audit.record(
                "tool_cancellation_late",
                task_id=task_id,
                status="warning",
                details={
                    "tool": tool_name,
                    "cancellation_state": cancellation.state.value,
                },
            )

        cancellation.mark_completed()

        self.tasks.transition(
            task_id,
            TaskStatus.COMPLETED,
            result="Eksekusi tool berhasil.",
        )

        self.audit.record(
            "tool_execution_completed",
            task_id=task_id,
            status="success",
            details={"tool": tool_name},
        )

        return result

    def _transition_cancelled(
        self,
        task_id: str,
        result: str = "Eksekusi dibatalkan.",
    ) -> None:
        try:
            task = self.tasks.get_task(task_id)
            if self._can_transition(task, TaskStatus.CANCELLED):
                self.tasks.transition(task_id, TaskStatus.CANCELLED, result=result)
        except TaskError:
            pass

    def _transition_cancellation_pending(self, task_id: str) -> None:
        try:
            task = self.tasks.get_task(task_id)
            if self._can_transition(task, TaskStatus.CANCELLATION_PENDING):
                self.tasks.transition(
                    task_id,
                    TaskStatus.CANCELLATION_PENDING,
                    result=(
                        "Pembatalan diminta; tool belum mengonfirmasi berhenti."
                    ),
                )
        except TaskError:
            pass

    def _transition_failed(self, task_id: str, result: str) -> None:
        try:
            task = self.tasks.get_task(task_id)
            if self._can_transition(task, TaskStatus.FAILED):
                self.tasks.transition(task_id, TaskStatus.FAILED, result=result)
        except TaskError:
            pass
