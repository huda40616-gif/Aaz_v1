"""Orchestrator tunggal untuk sistem Multi-Agent Agentic AI Zero.

Hanya ada satu Orchestrator yang mengendalikan alur. Agen peran tidak
saling memanggil; mereka menerima input dari Orchestrator dan mengembalikan
hasil yang divalidasi sebelum diteruskan ke peran berikutnya. Researcher
diimplementasikan sebagai peran Explore/Auditor. Executor adalah komponen
eksekusi, bukan salah satu dari enam role canonical P-004. Build/Implementer
adalah tahap metadata proposal-only untuk CREATE; ia bukan model/proses
terpisah dan tidak menulis file.
"""

import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from agents.build import BuildImplementer, BuildProposalError
from agents.contracts import AgentMessage, MessageContractError
from agents.executor import Executor, ExecutorError, READ_ONLY_TOOLS
from agents.models import (
    BuildProposal,
    ExecutionRecord,
    OrchestrationRecord,
    OrchestrationResult,
    Plan,
    PlanStep,
)
from agents.planner import Planner, PlanError
from agents.process_verifier import ProcessVerifier
from agents.researcher import Researcher
from agents.reviewer import Reviewer
from agents.verifier import Verifier
from memory.task_memory import MemoryError as MemoryValidationError
from memory.task_memory import TaskMemory
from providers.freellmapi import ProviderError
from runtime.agent_runtime import AgentRuntime, AgentRuntimeError
from runtime.cancellation import (
    CancellationPending,
    CancellationRequested,
    CancellationToken,
)
from runtime.task_manager import (
    TERMINAL_STATUSES,
    TaskError,
    TaskManager,
    TaskStatus,
)
from security.audit import AuditLogger
from security.redaction import contains_secret, redact_value


MAX_GOAL_LENGTH = 20_000


class OrchestratorError(ValueError):
    """Kesalahan penggunaan Orchestrator."""


class AgentTimeoutError(TimeoutError):
    """Pemanggilan agen melampaui batas waktu."""


@dataclass(frozen=True, slots=True)
class OrchestratorConfig:
    max_steps: int = 8
    max_iterations: int = 8
    timeout_seconds: int = 1800  # multi-agent lokal berurutan
    per_agent_timeout_seconds: int = 300  # inferensi lokal lambat
    max_retries: int = 1
    max_active_agents: int = 1
    max_messages: int = 32
    persist_memory: bool = False

    def __post_init__(self) -> None:
        if not 1 <= self.max_steps <= 8:
            raise ValueError("max_steps harus antara 1 dan 8.")
        if not 1 <= self.max_iterations <= 20:
            raise ValueError("max_iterations harus antara 1 dan 20.")
        if not 1 <= self.timeout_seconds <= 3600:
            raise ValueError("timeout_seconds tidak valid.")
        if not 1 <= self.per_agent_timeout_seconds <= 900:
            raise ValueError("per_agent_timeout_seconds tidak valid.")
        if not 0 <= self.max_retries <= 3:
            raise ValueError("max_retries tidak valid.")
        if self.max_active_agents != 1:
            raise ValueError(
                "max_active_agents harus 1; eksekusi paralel belum aman "
                "untuk perangkat RAM terbatas."
            )
        if not 8 <= self.max_messages <= 200:
            raise ValueError("max_messages tidak valid.")


def classify_error(exc: BaseException) -> tuple[str, str]:
    """Klasifikasikan kegagalan tanpa mengungkap isi prompt/respons."""
    if isinstance(exc, CancellationPending):
        return (
            "cancellation_pending",
            "Pembatalan diminta, tetapi tool belum berhenti.",
        )

    if isinstance(exc, CancellationRequested):
        return "cancelled", "Eksekusi dibatalkan secara kooperatif."

    if isinstance(exc, AgentTimeoutError):
        return "timeout", "Agen melampaui batas waktu."

    if isinstance(exc, PlanError):
        return "invalid_output", "Rencana tidak valid."

    if isinstance(exc, BuildProposalError):
        return "invalid_output", "Build proposal tidak valid."

    if isinstance(exc, MessageContractError):
        return "invalid_output", "Kontrak pesan antaragen tidak valid."

    if isinstance(exc, ProviderError):
        text = str(exc).lower()
        if "timeout" in text:
            return "provider_timeout", "Provider timeout."
        if "tidak dapat terhubung" in text or "connection" in text:
            return "provider_unavailable", "Provider tidak tersedia."
        if "http" in text:
            return "provider_error", "Provider mengembalikan error HTTP."
        if "json" in text or "format" in text or "content" in text:
            return "provider_invalid_response", "Respons provider tidak valid."
        return "provider_error", "Provider gagal."

    if isinstance(exc, MemoryValidationError):
        return "memory_error", "Memory menolak data."

    if isinstance(exc, ExecutorError):
        return "execution_error", "Executor menolak atau gagal mengeksekusi."

    if isinstance(exc, AgentRuntimeError):
        return "runtime_error", "Runtime menolak tindakan."

    if isinstance(exc, TaskError):
        return "task_error", "Status task tidak valid."

    return "internal_error", "Kegagalan internal."


def _run_with_timeout(
    fn: Callable[[], Any],
    timeout: float,
    *,
    token: CancellationToken | None = None,
    grace_seconds: float = 0.25,
) -> Any:
    """Jalankan callable di thread daemon dengan batas waktu dan token.

    Thread tidak dapat dihentikan paksa. Saat batas tercapai, token diminta
    berhenti. Jika worker masih hidup setelah grace period,
    :class:`CancellationPending` diangkat agar Orchestrator tidak mengklaim
    task sudah benar-benar berhenti.
    """
    if timeout <= 0:
        if token is not None:
            token.request("deadline_exceeded")
        raise AgentTimeoutError("Batas waktu habis.")

    result: dict[str, Any] = {}

    def target() -> None:
        try:
            result["value"] = fn()
        except BaseException as exc:  # diteruskan ke thread pemanggil
            result["error"] = exc

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(timeout)

    if worker.is_alive():
        if token is not None:
            token.request("deadline_exceeded")
        worker.join(max(0.0, grace_seconds))

        if worker.is_alive():
            if token is not None:
                token.mark_failed()
            raise CancellationPending("deadline_exceeded")

        raise AgentTimeoutError("Agen melampaui batas waktu.")

    if "error" in result:
        if token is not None and token.requested and not token.failed:
            token.acknowledge()
        raise result["error"]

    if token is not None and token.requested and not token.failed:
        # Worker sudah benar-benar berhenti; catat sebagai acknowledged.
        token.acknowledge()

    return result.get("value")


class MultiAgentOrchestrator:
    """Orchestrate six roles and the controlled Executor/Writer components."""

    def __init__(
        self,
        runtime: AgentRuntime | None = None,
        *,
        planner: Planner | None = None,
        build: BuildImplementer | None = None,
        researcher: Researcher | None = None,
        reviewer: Reviewer | None = None,
        verifier: Verifier | ProcessVerifier | None = None,
        memory: TaskMemory | None = None,
        audit: AuditLogger | None = None,
        config: OrchestratorConfig | None = None,
        research_root: Path | str | None = None,
        research_sources: list[str] | None = None,
        tasks: TaskManager | None = None,
    ) -> None:
        self.runtime = runtime or AgentRuntime()

        # Audit dan TaskManager harus sama dengan yang dipakai Runtime agar
        # bukti verifikasi dan status task tidak berasal dari dua sumber.
        if audit is not None:
            self.runtime.audit = audit
        self.audit = self.runtime.audit

        if tasks is not None:
            self.runtime.tasks = tasks
        self.tasks = self.runtime.tasks

        self.config = config or OrchestratorConfig()

        self.planner = planner or Planner(
            self.runtime.llm,
            max_retries=self.config.max_retries,
        )
        self.build = build or BuildImplementer()
        default_root = (
            Path(research_root)
            if research_root is not None
            else Path(__file__).resolve().parent.parent / "workspace"
        )
        self.researcher = researcher or Researcher(default_root)
        self.executor = Executor(
            self.runtime,
            max_operations=max(
                10,
                self.config.max_steps * (self.config.max_retries + 1) + 2,
            ),
        )
        self.reviewer = reviewer or Reviewer()
        self.verifier = verifier or ProcessVerifier()
        self.memory = memory or TaskMemory()
        self.research_sources = (
            list(research_sources) if research_sources is not None else None
        )

        self._records: dict[str, OrchestrationRecord] = {}
        self._deadlines: dict[str, float] = {}
        self._tokens: dict[str, CancellationToken] = {}

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def submit(self, goal: str) -> OrchestrationResult:
        if not isinstance(goal, str) or not goal.strip():
            raise OrchestratorError("Tujuan tugas tidak boleh kosong.")
        if len(goal) > MAX_GOAL_LENGTH:
            raise OrchestratorError("Tujuan tugas terlalu panjang.")
        if contains_secret(goal):
            raise OrchestratorError(
                "Tujuan memuat pola kredensial dan tidak diproses."
            )

        task = self.tasks.create_task(
            "Multi-Agent: " + goal.strip()[:200],
            metadata={"kind": "multi_agent"},
        )

        # Eksekusi tetap sinkron dan berurutan; antrean hanya menegakkan
        # batas jumlah task yang menunggu dan urutan FIFO.
        self.tasks.enqueue_task(task.id)
        dequeued = self.tasks.dequeue_task()

        if dequeued is None or dequeued.id != task.id:
            raise OrchestratorError("Antrean task tidak konsisten.")

        self.tasks.transition(task.id, TaskStatus.PLANNING)
        self._deadlines[task.id] = (
            time.monotonic() + self.config.timeout_seconds
        )
        self._tokens[task.id] = CancellationToken.with_timeout(
            float(self.config.timeout_seconds)
        )

        record = OrchestrationRecord(
            task_id=task.id,
            goal=goal.strip(),
            status="planning",
        )
        self._records[task.id] = record

        self.audit.record(
            "orchestrator_task_started",
            task_id=task.id,
            details={"goal_length": len(record.goal)},
        )

        return self._run(record)

    def approve(self, approval_id: str) -> OrchestrationResult:
        record = self._find_by_approval(approval_id)

        if record.pending_prepared is None or record.pending_step is None:
            raise OrchestratorError("Tidak ada langkah yang menunggu approval.")

        prepared = record.pending_prepared
        step = record.pending_step

        self._deadlines[record.task_id] = (
            time.monotonic() + self.config.timeout_seconds
        )
        token = self._tokens.get(record.task_id)
        approval_committed = False

        try:
            self.executor.validate_pending(prepared, approval_id)
            if step.tool == "write_file":
                proposal = record.pending_proposal
                if proposal is None or prepared.get("arguments") != step.arguments:
                    raise BuildProposalError(
                        "Approval tidak terikat pada proposal Build yang ditinjau."
                    )
                current = self.build.propose(
                    task_id=record.task_id,
                    step=step,
                )
                if (
                    current.task_id != proposal.task_id
                    or current.step_id != proposal.step_id
                    or current.operation != proposal.operation
                    or current.path != proposal.path
                    or current.content_bytes != proposal.content_bytes
                    or current.content_sha256 != proposal.content_sha256
                    or self.reviewer.review_proposal(proposal).status != "PASS"
                ):
                    raise BuildProposalError(
                        "Proposal Build berubah atau gagal saat pemeriksaan approval."
                    )
            elif record.pending_proposal is not None:
                raise BuildProposalError(
                    "Proposal Build tidak cocok dengan langkah pending."
                )
            # The orchestration/UI approval boundary records the explicit
            # interactive decision before Executor receives the approved
            # action. This is not authenticated Owner identity/OS isolation.
            self.runtime.approve(approval_id)
            approval_committed = True
            execution = _run_with_timeout(
                lambda: self.executor.complete_approved(
                    prepared,
                    approval_id,
                    cancellation=token,
                ),
                self._call_timeout(record),
                token=token,
            )
        except BaseException as exc:
            if not approval_committed:
                self._discard_pending_if_unapproved(record, prepared, approval_id)
            return self._fail(record, exc)

        record.records.append(execution)
        record.pending_prepared = None
        record.pending_step = None
        record.pending_proposal = None
        record.pending_subtask_id = None
        record.pending_approval_id = None
        record.touch()

        if execution.status == "cancelled":
            return self._cancelled(record, acknowledged=True)

        if execution.status == "cancellation_pending":
            return self._cancellation_pending(record)

        self.tasks.transition(record.task_id, TaskStatus.RUNNING)

        self.audit.record(
            "orchestrator_approval_granted",
            task_id=record.task_id,
            status="info",
            details={"step_id": step.id, "tool": step.tool},
        )

        if execution.status != "completed":
            return self._fail(
                record,
                ExecutorError("Eksekusi setelah approval gagal."),
                error_type="execution_error",
            )

        self._remember_step(record, execution)
        return self._continue_after_approval(record)

    def reject(self, approval_id: str) -> OrchestrationResult:
        record = self._find_by_approval(approval_id)

        if record.pending_prepared is None or record.pending_step is None:
            raise OrchestratorError("Tidak ada langkah yang menunggu approval.")

        prepared = record.pending_prepared
        step = record.pending_step

        try:
            rejected_task_id = self.runtime.reject(approval_id)
            if rejected_task_id != prepared.get("task_id"):
                raise OrchestratorError(
                    "Penolakan tidak cocok dengan task Executor."
                )
            self.executor.forget_pending(prepared)
        except BaseException as exc:
            return self._fail(record, exc)

        record.pending_prepared = None
        record.pending_step = None
        record.pending_proposal = None
        record.pending_subtask_id = None
        record.pending_approval_id = None
        record.status = "failed"
        record.error = "Tindakan ditolak pengguna."
        record.error_type = "approval_rejected"
        record.touch()

        self._transition_failed(record)
        self.audit.record(
            "orchestrator_approval_rejected",
            task_id=record.task_id,
            status="warning",
            details={"step_id": step.id},
        )
        return self._result(record)

    def cancel(self, task_id: str) -> bool:
        record = self._records.get(task_id)

        if record is None:
            raise OrchestratorError("Task tidak ditemukan.")
        if record.status in {"completed", "failed", "cancelled"}:
            return False

        token = self._tokens.get(task_id)

        if token is not None:
            token.request("user_cancelled")

        # Jika agen/tool masih berjalan dan belum mengakui pembatalan,
        # jangan klaim task sudah benar-benar berhenti.
        if (
            record.status == "running"
            and token is not None
            and token.requested
            and not token.acknowledged
        ):
            record.cancelled = True
            record.status = "cancellation_pending"
            record.error = (
                "Pembatalan diminta; tool belum mengonfirmasi berhenti."
            )
            record.error_type = "cancellation_pending"
            record.touch()
            try:
                self.tasks.transition(
                    task_id,
                    TaskStatus.CANCELLATION_PENDING,
                    result=record.error,
                )
            except TaskError:
                pass
            self.audit.record(
                "orchestrator_cancellation_pending",
                task_id=task_id,
                status="warning",
                details={"tool_still_running": True},
            )
            return True

        record.cancelled = True

        if record.pending_prepared is not None and record.pending_approval_id:
            try:
                rejected_task_id = self.runtime.reject(
                    record.pending_approval_id
                )
                if rejected_task_id != record.pending_prepared.get("task_id"):
                    raise OrchestratorError(
                        "Pembatalan tidak cocok dengan task Executor."
                    )
                self.executor.forget_pending(record.pending_prepared)
            except BaseException:
                pass

        record.pending_prepared = None
        record.pending_step = None
        record.pending_proposal = None
        record.pending_subtask_id = None
        record.pending_approval_id = None
        record.status = "cancelled"
        record.error = "Task dibatalkan pengguna."
        record.error_type = "cancelled"
        record.touch()

        try:
            self.tasks.cancel_task(task_id, result="Task dibatalkan pengguna.")
        except TaskError:
            pass

        self.audit.record(
            "orchestrator_task_cancelled",
            task_id=task_id,
            status="warning",
        )
        return True

    def get_task(self, task_id: str) -> OrchestrationRecord:
        record = self._records.get(task_id)
        if record is None:
            raise OrchestratorError("Task tidak ditemukan.")
        return record

    def list_tasks(self) -> list[OrchestrationRecord]:
        return list(self._records.values())

    def task_result(self, task_id: str) -> OrchestrationResult:
        """Bentuk hasil akhir yang konsisten untuk satu task."""
        return self._result(self.get_task(task_id))

    # ------------------------------------------------------------------
    # Alur utama
    # ------------------------------------------------------------------
    def _run(self, record: OrchestrationRecord) -> OrchestrationResult:
        try:
            plan = self._make_plan(record)
        except BaseException as exc:
            return self._fail(record, exc)

        record.plan = plan
        record.status = "running"
        record.touch()

        if len(plan.steps) > self.config.max_steps:
            return self._fail(
                record,
                PlanError("Jumlah langkah melebihi batas Orchestrator."),
                error_type="iteration_limit",
            )

        if plan.needs_research:
            try:
                research = self._do_research(record)
            except BaseException as exc:
                return self._fail(record, exc)

            record.research = research

            if research.status != "PASS":
                return self._fail(
                    record,
                    OrchestratorError(
                        "Riset wajib tidak menghasilkan bukti yang cukup."
                    ),
                    error_type="research_failed",
                )

        ordered_steps = self._order_steps(plan)
        return self._run_steps(record, ordered_steps, start_index=0)

    def _continue_after_approval(
        self,
        record: OrchestrationRecord,
    ) -> OrchestrationResult:
        if record.plan is None:
            return self._fail(
                record,
                OrchestratorError("Rencana hilang setelah approval."),
            )

        ordered_steps = self._order_steps(record.plan)
        next_index = len(record.records)

        if next_index > len(ordered_steps):
            return self._finish(record)

        return self._run_steps(record, ordered_steps, start_index=next_index)

    def _run_steps(
        self,
        record: OrchestrationRecord,
        steps: tuple[PlanStep, ...],
        *,
        start_index: int,
    ) -> OrchestrationResult:
        completed_ids: set[str] = {item.step_id for item in record.records}

        for step in steps[start_index:]:
            token = self._tokens.get(record.task_id)

            if token is not None and token.requested:
                if token.acknowledged:
                    return self._cancelled(record, acknowledged=True)
                return self._cancellation_pending(record)

            if record.cancelled:
                record.status = "cancelled"
                return self._result(record)

            if self._deadline_exceeded(record):
                return self._fail(
                    record,
                    AgentTimeoutError("Batas waktu task tercapai."),
                    error_type="timeout",
                )

            if len(record.records) >= self.config.max_iterations:
                return self._fail(
                    record,
                    OrchestratorError("Batas iterasi task tercapai."),
                    error_type="iteration_limit",
                )

            missing = [
                dependency
                for dependency in step.depends_on
                if dependency not in completed_ids
            ]
            if missing:
                return self._fail(
                    record,
                    OrchestratorError(
                        "Deadlock: dependency belum selesai."
                    ),
                    error_type="deadlock",
                )

            if step.tool is None:
                execution = ExecutionRecord(
                    step_id=step.id,
                    status="completed",
                    tool=None,
                    result_summary="analysis_only",
                )
                record.records.append(execution)
                completed_ids.add(step.id)
                self._remember_step(record, execution)
                self._emit(
                    record,
                    role="executor",
                    input_payload={"step_id": step.id, "kind": "analysis"},
                    output_payload={"status": "completed"},
                    status="completed",
                )
                record.touch()
                continue

            proposal: BuildProposal | None = None
            if step.tool not in READ_ONLY_TOOLS:
                if step.tool != "write_file":
                    return self._fail(
                        record,
                        BuildProposalError(
                            "Build hanya mengizinkan write_file CREATE-only."
                        ),
                        error_type="invalid_output",
                    )
                try:
                    proposal = self._call_agent(
                        record,
                        "build",
                        lambda step=step: self.build.propose(
                            task_id=record.task_id,
                            step=step,
                        ),
                    )
                    proposal_review = self._call_agent(
                        record,
                        "reviewer",
                        lambda proposal=proposal: (
                            self.reviewer.review_proposal(proposal)
                        ),
                    )
                except BaseException as exc:
                    return self._fail(record, exc)

                if proposal_review.status != "PASS":
                    return self._fail(
                        record,
                        BuildProposalError(
                            "Reviewer tidak menerima proposal Build."
                        ),
                        error_type="proposal_review_failed",
                    )
                record.proposals.append(proposal)
                self._emit(
                    record,
                    role="build",
                    input_payload={"step_id": step.id, "task_id": record.task_id},
                    output_payload=proposal.to_dict(),
                    status="completed",
                )
                self._emit(
                    record,
                    role="reviewer",
                    input_payload={"proposal_id": proposal.proposal_id},
                    output_payload={"status": proposal_review.status},
                    status="completed",
                    evidence=proposal_review.evidence,
                )

            attempts = 0

            while True:
                try:
                    prepared = self._call_agent(
                        record,
                        "executor",
                        lambda step=step: self.executor.begin(
                            step,
                            cancellation=self._tokens.get(record.task_id),
                        ),
                    )
                except BaseException as exc:
                    return self._fail(record, exc)

                if prepared["status"] == "waiting_approval":
                    record.pending_prepared = prepared
                    record.pending_step = step
                    record.pending_proposal = proposal
                    record.pending_subtask_id = prepared["task_id"]
                    record.pending_approval_id = prepared["approval_id"]
                    record.status = "waiting_approval"
                    record.touch()

                    self.tasks.transition(
                        record.task_id,
                        TaskStatus.WAITING_APPROVAL,
                    )
                    self.audit.record(
                        "orchestrator_approval_waiting",
                        task_id=record.task_id,
                        status="warning",
                        details={
                            "step_id": step.id,
                            "tool": step.tool,
                        },
                    )
                    return self._result(record)

                if step.tool not in READ_ONLY_TOOLS:
                    return self._fail(
                        record,
                        BuildProposalError(
                            "Mutasi tidak dapat dijalankan tanpa Owner approval."
                        ),
                        error_type="approval_required",
                    )

                try:
                    execution = self._call_agent(
                        record,
                        "executor",
                        lambda prepared=prepared: self.executor.complete(
                            prepared,
                            cancellation=self._tokens.get(record.task_id),
                        ),
                    )
                except BaseException as exc:
                    return self._fail(record, exc)

                if execution.status == "cancelled":
                    record.records.append(execution)
                    return self._cancelled(record, acknowledged=True)

                if execution.status == "cancellation_pending":
                    record.records.append(execution)
                    return self._cancellation_pending(record)

                if execution.status == "completed":
                    record.records.append(execution)
                    completed_ids.add(step.id)
                    self._remember_step(record, execution)
                    self.audit.record(
                        "orchestrator_step_completed",
                        task_id=record.task_id,
                        status="success",
                        details={
                            "step_id": step.id,
                            "tool": step.tool,
                        },
                    )
                    self._emit(
                        record,
                        role="executor",
                        input_payload={"step_id": step.id, "tool": step.tool},
                        output_payload={
                            "status": "completed",
                            "summary": execution.result_summary,
                        },
                        status="completed",
                    )
                    record.touch()
                    break

                if (
                    step.tool in READ_ONLY_TOOLS
                    and attempts < self.config.max_retries
                ):
                    attempts += 1
                    self.audit.record(
                        "orchestrator_step_retry",
                        task_id=record.task_id,
                        status="warning",
                        details={
                            "step_id": step.id,
                            "attempt": attempts,
                        },
                    )
                    continue

                record.records.append(execution)
                return self._fail(
                    record,
                    ExecutorError("Langkah eksekusi gagal."),
                    error_type="execution_error",
                )

        return self._finish(record)

    def _finish(self, record: OrchestrationRecord) -> OrchestrationResult:
        token = self._tokens.get(record.task_id)

        if token is not None and token.requested:
            if token.acknowledged:
                return self._cancelled(record, acknowledged=True)
            return self._cancellation_pending(record)

        if record.cancelled:
            record.status = "cancelled"
            return self._result(record)

        task = self.tasks.get_task(record.task_id)

        if task.status == TaskStatus.CANCELLED:
            record.status = "cancelled"
            record.error = "Task dibatalkan pengguna."
            record.error_type = "cancelled"
            return self._result(record)

        if record.plan is None:
            return self._fail(
                record,
                OrchestratorError("Rencana tidak tersedia."),
            )

        try:
            review = self._call_agent(
                record,
                "reviewer",
                lambda: self.reviewer.review(
                    plan=record.plan,
                    records=record.records,
                    research=record.research,
                ),
            )
        except BaseException as exc:
            return self._fail(record, exc)

        record.review = review

        if record.cancelled:
            record.status = "cancelled"
            return self._result(record)

        self.audit.record(
            "orchestrator_review_completed",
            task_id=record.task_id,
            status="success" if review.status == "PASS" else "warning",
            details={"review_status": review.status},
        )
        self._emit(
            record,
            role="reviewer",
            input_payload={"step_count": len(record.plan.steps)},
            output_payload={"status": review.status},
            status="completed" if review.status == "PASS" else "failed",
        )

        audit_events = self.audit.read_events()

        try:
            verification = self._call_agent(
                record,
                "verifier",
                lambda: self.verifier.verify(
                    task_id=record.task_id,
                    plan=record.plan,
                    records=record.records,
                    audit_events=audit_events,
                ),
            )
        except BaseException as exc:
            return self._fail(record, exc)

        record.verification = verification

        if record.cancelled:
            record.status = "cancelled"
            return self._result(record)

        self.audit.record(
            "orchestrator_verification_completed",
            task_id=record.task_id,
            status="success" if verification.status == "PASS" else "warning",
            details={"verification_status": verification.status},
        )
        self._emit(
            record,
            role="verifier",
            input_payload={"record_count": len(record.records)},
            output_payload={"status": verification.status},
            status="completed" if verification.status == "PASS" else "failed",
        )

        if review.status != "PASS":
            record.status = "failed"
            record.error = f"Review tidak lulus: {review.status}."
            record.error_type = "review_failed"
            record.touch()
            self._transition_failed(record)
            self.audit.record(
                "orchestrator_task_failed",
                task_id=record.task_id,
                status="error",
                details={"reason": "review_failed"},
            )
            return self._result(record)

        if verification.status != "PASS":
            record.status = "failed"
            record.error = (
                f"Verifikasi tidak lulus: {verification.status}."
            )
            record.error_type = "verification_failed"
            record.touch()
            self._transition_failed(record)
            self.audit.record(
                "orchestrator_task_failed",
                task_id=record.task_id,
                status="error",
                details={"reason": "verification_failed"},
            )
            return self._result(record)

        current_status = self.tasks.get_task(record.task_id).status

        if current_status == TaskStatus.CANCELLED:
            record.status = "cancelled"
            record.error = "Task dibatalkan pengguna."
            record.error_type = "cancelled"
            return self._result(record)

        try:
            if current_status != TaskStatus.RUNNING:
                self.tasks.transition(record.task_id, TaskStatus.RUNNING)

            self.tasks.transition(
                record.task_id,
                TaskStatus.COMPLETED,
                result="Multi-Agent task selesai dan terverifikasi.",
            )
        except TaskError:
            return self._fail(
                record,
                OrchestratorError("Status task berubah sebelum penyelesaian."),
                error_type="task_error",
            )

        record.status = "completed"
        record.touch()

        self.audit.record(
            "orchestrator_task_completed",
            task_id=record.task_id,
            status="success",
            details={
                "step_count": len(record.plan.steps),
                "review_status": review.status,
                "verification_status": verification.status,
            },
        )
        self._remember_summary(record)

        return self._result(record)

    # ------------------------------------------------------------------
    # Agen dan utilitas
    # ------------------------------------------------------------------
    def _make_plan(self, record: OrchestrationRecord) -> Plan:
        self._audit_agent_invoked(record, "planner")
        plan = self._call_agent(
            record,
            "planner",
            lambda: self.planner.plan(
                record.goal,
                self.runtime.list_tools(),
            ),
        )
        self.audit.record(
            "orchestrator_plan_created",
            task_id=record.task_id,
            details={
                "step_count": len(plan.steps),
                "tool_count": len(plan.tool_steps),
            },
        )
        self._emit(
            record,
            role="planner",
            input_payload={"goal_length": len(record.goal)},
            output_payload={
                "step_count": len(plan.steps),
                "steps": [
                    {"id": step.id, "tool": step.tool}
                    for step in plan.steps
                ],
            },
            status="completed",
        )
        return plan

    def _do_research(self, record: OrchestrationRecord):
        self._audit_agent_invoked(record, "explore")
        research = self._call_agent(
            record,
            "explore",
            lambda: self.researcher.research(
                record.goal,
                self.research_sources,
            ),
        )
        self.audit.record(
            "orchestrator_research_completed",
            task_id=record.task_id,
            status="success" if research.status == "PASS" else "warning",
            details={
                "research_status": research.status,
                "finding_count": len(research.findings),
            },
        )
        self._emit(
            record,
            role="explore",
            input_payload={"goal_length": len(record.goal)},
            output_payload=research.summary(),
            status="completed" if research.status == "PASS" else "failed",
        )
        return research

    def _call_agent(
        self,
        record: OrchestrationRecord,
        role: str,
        fn: Callable[[], Any],
    ) -> Any:
        if record.cancelled:
            raise OrchestratorError("Task sudah dibatalkan.")

        token = self._tokens.get(record.task_id)

        if token is not None and token.requested:
            raise CancellationRequested(token.reason or "cancelled")

        timeout = self._call_timeout(record)
        return _run_with_timeout(fn, timeout, token=token)

    def _call_timeout(self, record: OrchestrationRecord) -> float:
        deadline = self._deadlines.get(
            record.task_id,
            time.monotonic() + self.config.timeout_seconds,
        )
        remaining = deadline - time.monotonic()

        if remaining <= 0:
            raise AgentTimeoutError("Batas waktu task tercapai.")

        return min(self.config.per_agent_timeout_seconds, remaining)

    def _deadline_exceeded(self, record: OrchestrationRecord) -> bool:
        deadline = self._deadlines.get(record.task_id)
        return deadline is not None and time.monotonic() >= deadline

    def _audit_agent_invoked(
        self,
        record: OrchestrationRecord,
        role: str,
    ) -> None:
        self.audit.record(
            "agent_invoked",
            task_id=record.task_id,
            details={"role": role},
        )

    def _emit(
        self,
        record: OrchestrationRecord,
        *,
        role: str,
        input_payload: dict[str, Any],
        output_payload: dict[str, Any],
        status: str,
        evidence: list[dict[str, Any]] | None = None,
    ) -> None:
        message = AgentMessage.create(
            task_id=record.task_id,
            role=role,
            input=input_payload,
            output=output_payload,
            status=status,
            evidence=evidence or [],
        )
        record.messages.append(message.to_dict())
        if len(record.messages) > self.config.max_messages:
            record.messages = record.messages[-self.config.max_messages :]

    def _remember_step(
        self,
        record: OrchestrationRecord,
        execution: ExecutionRecord,
    ) -> None:
        try:
            self.memory.remember(
                record.task_id,
                f"step:{execution.step_id}",
                execution.to_dict(),
                persistent=self.config.persist_memory,
            )
        except MemoryValidationError as exc:
            self.audit.record(
                "orchestrator_memory_rejected",
                task_id=record.task_id,
                status="warning",
                details={"error_type": type(exc).__name__},
            )

    def _remember_summary(self, record: OrchestrationRecord) -> None:
        try:
            self.memory.remember(
                record.task_id,
                "summary",
                {
                    "status": record.status,
                    "step_count": len(record.plan.steps) if record.plan else 0,
                    "review": record.review.status if record.review else None,
                    "verification": (
                        record.verification.status
                        if record.verification
                        else None
                    ),
                },
                persistent=self.config.persist_memory,
            )
        except MemoryValidationError as exc:
            self.audit.record(
                "orchestrator_memory_rejected",
                task_id=record.task_id,
                status="warning",
                details={"error_type": type(exc).__name__},
            )

    def _find_by_approval(self, approval_id: str) -> OrchestrationRecord:
        if not isinstance(approval_id, str) or not approval_id:
            raise OrchestratorError("ID approval tidak valid.")

        for record in self._records.values():
            if record.pending_approval_id == approval_id:
                return record

        raise OrchestratorError("Approval tidak ditemukan atau sudah dipakai.")

    def _discard_pending_if_unapproved(
        self,
        record: OrchestrationRecord,
        prepared: dict[str, Any],
        approval_id: str,
    ) -> None:
        """Invalidate a failed preflight without touching approved work."""
        try:
            status = self.runtime.approval_status(approval_id)
            if getattr(status, "value", status) != "pending":
                return
            rejected_task_id = self.runtime.reject(approval_id)
            if rejected_task_id != prepared.get("task_id"):
                return
            self.executor.forget_pending(prepared)
        except Exception as exc:
            self.audit.record(
                "orchestrator_pending_invalidation_failed",
                task_id=record.task_id,
                approval_id=approval_id,
                status="error",
                details={"error_type": type(exc).__name__},
            )
            return

        record.pending_prepared = None
        record.pending_step = None
        record.pending_proposal = None
        record.pending_subtask_id = None
        record.pending_approval_id = None

    @staticmethod
    def _order_steps(plan: Plan) -> tuple[PlanStep, ...]:
        remaining = list(plan.steps)
        ordered: list[PlanStep] = []
        completed: set[str] = set()

        while remaining:
            for step in remaining:
                if all(dep in completed for dep in step.depends_on):
                    ordered.append(step)
                    completed.add(step.id)
                    remaining.remove(step)
                    break
            else:
                raise PlanError("Rencana mengandung deadlock dependency.")

        return tuple(ordered)

    def _transition_failed(self, record: OrchestrationRecord) -> None:
        try:
            task = self.tasks.get_task(record.task_id)
            if task.status not in TERMINAL_STATUSES:
                if task.status == TaskStatus.PENDING:
                    self.tasks.transition(
                        record.task_id,
                        TaskStatus.FAILED,
                        result=record.error,
                    )
                else:
                    self.tasks.transition(
                        record.task_id,
                        TaskStatus.FAILED,
                        result=record.error,
                    )
        except TaskError:
            pass

    def _fail(
        self,
        record: OrchestrationRecord,
        exc: BaseException,
        *,
        error_type: str | None = None,
    ) -> OrchestrationResult:
        token = self._tokens.get(record.task_id)

        if isinstance(exc, CancellationPending):
            return self._cancellation_pending(record)

        if isinstance(exc, CancellationRequested):
            return self._cancelled(record, acknowledged=True)

        if record.cancelled:
            if token is not None and token.requested and not token.acknowledged:
                return self._cancellation_pending(record)
            return self._cancelled(record, acknowledged=True)

        inferred_type, safe_message = classify_error(exc)
        record.status = "failed"
        record.error_type = error_type or inferred_type
        record.error = safe_message
        record.touch()

        self._transition_failed(record)

        self.audit.record(
            "orchestrator_task_failed",
            task_id=record.task_id,
            status="error",
            details={
                "error_type": record.error_type,
                "error": redact_value(str(exc), max_string=300),
            },
        )
        return self._result(record)

    def _cancelled(
        self,
        record: OrchestrationRecord,
        *,
        acknowledged: bool,
    ) -> OrchestrationResult:
        record.cancelled = True
        record.status = "cancelled"
        record.error = (
            "Task dibatalkan; tool mengonfirmasi berhenti."
            if acknowledged
            else "Task dibatalkan pengguna."
        )
        record.error_type = "cancelled"
        record.pending_prepared = None
        record.pending_step = None
        record.pending_proposal = None
        record.pending_subtask_id = None
        record.pending_approval_id = None
        record.touch()

        try:
            task = self.tasks.get_task(record.task_id)
            if task.status == TaskStatus.CANCELLED:
                pass
            elif task.status in TERMINAL_STATUSES:
                pass
            else:
                self.tasks.cancel_task(
                    record.task_id,
                    result=record.error,
                )
        except TaskError:
            pass

        self.audit.record(
            "orchestrator_task_cancelled",
            task_id=record.task_id,
            status="warning",
            details={"acknowledged": True},
        )
        return self._result(record)

    def _cancellation_pending(
        self,
        record: OrchestrationRecord,
    ) -> OrchestrationResult:
        record.cancelled = True
        record.status = "cancellation_pending"
        record.error = (
            "Pembatalan diminta; tool belum mengonfirmasi berhenti. "
            "Task tidak dinyatakan berhenti."
        )
        record.error_type = "cancellation_pending"
        record.touch()

        try:
            task = self.tasks.get_task(record.task_id)
            if task.status not in TERMINAL_STATUSES and (
                task.status != TaskStatus.CANCELLATION_PENDING
            ):
                self.tasks.transition(
                    record.task_id,
                    TaskStatus.CANCELLATION_PENDING,
                    result=record.error,
                )
        except TaskError:
            pass

        self.audit.record(
            "orchestrator_cancellation_pending",
            task_id=record.task_id,
            status="error",
            details={"tool_still_running": True},
        )
        return self._result(record)

    def _result(self, record: OrchestrationRecord) -> OrchestrationResult:
        content = None

        if record.status == "completed" and record.plan is not None:
            content = (
                f"Task {record.task_id} selesai. "
                f"Langkah: {len(record.records)}/{len(record.plan.steps)}. "
                f"Review: {record.review.status if record.review else 'NOT_RUN'}. "
                "Verifikasi: "
                f"{record.verification.status if record.verification else 'NOT_RUN'}. "
                f"Rencana: {record.plan.summary()}"
            )

        return OrchestrationResult(
            task_id=record.task_id,
            status=record.status,
            content=content,
            error=record.error,
            error_type=record.error_type,
            approval_id=record.pending_approval_id,
            subtask_id=record.pending_subtask_id,
            review_status=record.review.status if record.review else None,
            verification_status=(
                record.verification.status if record.verification else None
            ),
            step_count=len(record.plan.steps) if record.plan else 0,
            completed_steps=len(record.records),
        )
