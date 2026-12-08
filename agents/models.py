"""Model data dan kontrak internal Multi-Agent F9.

Modul ini sengaja tidak menyimpan isi file mentah, prompt, atau respons
model. Yang disimpan hanya metadata, ringkasan, dan bukti yang dapat
diperiksa agar audit tidak membocorkan data sensitif.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any


ROLE_NAMES = (
    "orchestrator",
    "planner",
    "build",
    "explore",
    "reviewer",
    "verifier",
)

# Execution and writing are bounded components/services, not agent roles in
# the ratified P-004 six-role taxonomy.
COMPONENT_NAMES = ("executor",)
SERVICE_NAMES = ("writer_service",)
LEGACY_ROLE_ALIASES = frozenset({"researcher"})

ROLE_IMPLEMENTATION_MAP = MappingProxyType({
    "orchestrator": "agents.orchestrator.MultiAgentOrchestrator",
    "planner": "agents.planner.Planner",
    "build": "agents.build.BuildImplementer (proposal-only)",
    "explore": "agents.researcher.Researcher",
    "reviewer": "agents.reviewer.Reviewer",
    "verifier": "agents.process_verifier.ProcessVerifier",
})

ROLE_CAPABILITIES = MappingProxyType({
    "orchestrator": frozenset({"coordinate", "delegate"}),
    "planner": frozenset({"plan", "read"}),
    "build": frozenset({"propose_changes", "request_writer_create"}),
    "explore": frozenset({"read", "research"}),
    "reviewer": frozenset({"review"}),
    "verifier": frozenset({"verify_read_only"}),
    "executor": frozenset({"execute_policy_approved_tools"}),
    "writer_service": frozenset({"create_only"}),
})

VERIFICATION_STATUSES = {"PASS", "FAIL", "INCONCLUSIVE", "NOT_RUN"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def bounded_text(value: Any, *, limit: int = 2000) -> str:
    """Ubah nilai menjadi teks ringkas tanpa menyertakan struktur besar."""
    text = str(value)
    if len(text) > limit:
        return text[:limit] + "[TRUNCATED]"
    return text


@dataclass(frozen=True, slots=True)
class PlanStep:
    id: str
    description: str
    tool: str | None = None
    arguments: dict[str, Any] = field(default_factory=dict)
    depends_on: tuple[str, ...] = ()
    requires_research: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "description": self.description,
            "tool": self.tool,
            "arguments": self.arguments,
            "depends_on": list(self.depends_on),
            "requires_research": self.requires_research,
        }


@dataclass(frozen=True, slots=True)
class BuildProposal:
    """Metadata-only proposal for one CREATE operation; never mutates files."""

    proposal_id: str
    task_id: str
    step_id: str
    operation: str
    path: str
    content_bytes: int
    content_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "task_id": self.task_id,
            "step_id": self.step_id,
            "operation": self.operation,
            "path": self.path,
            "content_bytes": self.content_bytes,
            "content_sha256": self.content_sha256,
        }


@dataclass(frozen=True, slots=True)
class Plan:
    goal: str
    steps: tuple[PlanStep, ...]

    @property
    def needs_research(self) -> bool:
        return any(step.requires_research for step in self.steps)

    @property
    def tool_steps(self) -> tuple[PlanStep, ...]:
        return tuple(step for step in self.steps if step.tool)

    def summary(self) -> str:
        return "; ".join(
            f"{step.id}: {step.description}" for step in self.steps
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "goal": self.goal,
            "steps": [step.to_dict() for step in self.steps],
        }


@dataclass(slots=True)
class ResearchFinding:
    source: str
    excerpt: str
    untrusted: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "excerpt": self.excerpt,
            "untrusted": self.untrusted,
        }


@dataclass(slots=True)
class ResearchResult:
    status: str
    findings: list[ResearchFinding] = field(default_factory=list)
    scanned_sources: list[str] = field(default_factory=list)
    error: str | None = None

    def summary(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "finding_count": len(self.findings),
            "sources": list(self.scanned_sources),
            "error": self.error,
        }


@dataclass(slots=True)
class ExecutionRecord:
    step_id: str
    status: str
    tool: str | None = None
    subtask_id: str | None = None
    approval_id: str | None = None
    result_summary: str = ""
    error: str | None = None
    attempts: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "status": self.status,
            "tool": self.tool,
            "subtask_id": self.subtask_id,
            "approval_id": self.approval_id,
            "result_summary": self.result_summary,
            "error": self.error,
            "attempts": self.attempts,
        }


@dataclass(slots=True)
class ReviewResult:
    status: str
    findings: list[str] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.status not in VERIFICATION_STATUSES:
            raise ValueError("Status review tidak valid.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "findings": list(self.findings),
            "evidence": list(self.evidence),
        }


@dataclass(slots=True)
class VerificationResult:
    status: str
    findings: list[str] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.status not in VERIFICATION_STATUSES:
            raise ValueError("Status verifikasi tidak valid.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "findings": list(self.findings),
            "evidence": list(self.evidence),
        }


@dataclass(slots=True)
class OrchestrationRecord:
    task_id: str
    goal: str
    status: str = "pending"
    plan: Plan | None = None
    research: ResearchResult | None = None
    records: list[ExecutionRecord] = field(default_factory=list)
    proposals: list[BuildProposal] = field(default_factory=list)
    review: ReviewResult | None = None
    verification: VerificationResult | None = None
    pending_step: PlanStep | None = None
    pending_proposal: BuildProposal | None = None
    pending_prepared: dict[str, Any] | None = None
    pending_subtask_id: str | None = None
    pending_approval_id: str | None = None
    error: str | None = None
    error_type: str | None = None
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)
    cancelled: bool = False
    messages: list[dict[str, Any]] = field(default_factory=list)

    def touch(self) -> None:
        self.updated_at = now_iso()


@dataclass
class OrchestrationResult:
    task_id: str
    status: str
    content: str | None = None
    error: str | None = None
    error_type: str | None = None
    approval_id: str | None = None
    subtask_id: str | None = None
    review_status: str | None = None
    verification_status: str | None = None
    step_count: int = 0
    completed_steps: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "status": self.status,
            "content": self.content,
            "error": self.error,
            "error_type": self.error_type,
            "approval_id": self.approval_id,
            "subtask_id": self.subtask_id,
            "review_status": self.review_status,
            "verification_status": self.verification_status,
            "step_count": self.step_count,
            "completed_steps": self.completed_steps,
        }
