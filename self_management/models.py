"""Model domain untuk sistem otonom Agentic AI Zero v2 (AAZ v2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class DepartmentId(str, Enum):
    RESEARCH = "research"
    PLANNING = "planning"
    DEVELOPMENT = "development"
    OPERATIONS = "operations"
    BUSINESS = "business"
    QUALITY = "quality"


class DepartmentStatus(str, Enum):
    IDLE = "siap"
    ACTIVE = "aktif"
    HEALING = "memulihkan"
    BLOCKED = "diblokir"
    DEGRADED = "terdegradasi"


class DeleteRequestStatus(str, Enum):
    PENDING_OWNER_APPROVAL = "PENDING_OWNER_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXECUTED = "EXECUTED"
    CANCELLED = "CANCELLED"


class ServiceHealthStatus(str, Enum):
    HEALTHY = "HEALTHY"
    UNAVAILABLE = "UNAVAILABLE"
    HEALING = "HEALING"
    DEGRADED = "DEGRADED"
    TIMEOUT = "TIMEOUT"


@dataclass(slots=True)
class DepartmentState:
    department_id: DepartmentId
    display_name: str
    mapped_agents: str
    status: DepartmentStatus = DepartmentStatus.IDLE
    current_task: str = ""
    last_error: str = ""
    updated_at: str = field(default_factory=utc_now_iso)


DEFAULT_DEPARTMENTS: tuple[DepartmentState, ...] = (
    DepartmentState(
        department_id=DepartmentId.RESEARCH,
        display_name="Riset & Intelijen",
        mapped_agents="Researcher",
        current_task="Siap mengumpulkan referensi dan konteks teknis.",
    ),
    DepartmentState(
        department_id=DepartmentId.PLANNING,
        display_name="Perencanaan & Strategi",
        mapped_agents="Planner",
        current_task="Siap menyusun rencana bertahap dan spesifikasi.",
    ),
    DepartmentState(
        department_id=DepartmentId.DEVELOPMENT,
        display_name="Pengembangan & Rekayasa",
        mapped_agents="Executor (Dev)",
        current_task="Siap melakukan perbaikan via working copy terisolasi.",
    ),
    DepartmentState(
        department_id=DepartmentId.OPERATIONS,
        display_name="Operasi & Infrastruktur",
        mapped_agents="Executor (Ops) & Health Monitor",
        current_task="Memantau port 3001 dan layanan Termux secara otomatis.",
    ),
    DepartmentState(
        department_id=DepartmentId.BUSINESS,
        display_name="Bisnis & Keuangan",
        mapped_agents="Planner & Researcher (Biz)",
        current_task="Memprioritaskan model gratis (Budget Guard aktif).",
    ),
    DepartmentState(
        department_id=DepartmentId.QUALITY,
        display_name="Kualitas & Tata Kelola",
        mapped_agents="Reviewer & Verifier",
        current_task="Menegakkan pengujian, redaksi, dan Delete Approval Gate.",
    ),
)


@dataclass(slots=True)
class DeleteApprovalRecord:
    request_id: str
    target_path: str
    reason: str
    requested_by: str
    status: DeleteRequestStatus = DeleteRequestStatus.PENDING_OWNER_APPROVAL
    created_at: str = field(default_factory=utc_now_iso)
    decided_at: str | None = None
    executed_at: str | None = None
    decided_by: str | None = None
    fingerprint: str = ""


@dataclass(slots=True)
class ServiceHealthSnapshot:
    service_id: str
    endpoint: str
    status: ServiceHealthStatus
    latency_ms: int = 0
    auto_heal_count: int = 0
    last_checked_at: str = field(default_factory=utc_now_iso)
    last_healed_at: str | None = None
    detail: str = ""


@dataclass(slots=True)
class MutationResult:
    snapshot_id: str
    working_copy_path: str
    target_path: str
    test_passed: bool
    committed: bool
    rolled_back: bool
    detail: str = ""
