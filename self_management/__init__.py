"""Paket Self-Management Engine otonom untuk Agentic AI Zero v2 (AAZ v2)."""

from self_management.backup_manager import BackupManager, BackupError
from self_management.control_server import AazControlServer
from self_management.delete_gate import DeleteApprovalError, DeleteApprovalGate
from self_management.dependency_and_builder import (
    AutoBuilder,
    AutoInstaller,
    DependencyManager,
    TestEngine,
)
from self_management.health_and_repair import SelfHealMonitor, SelfRepairEngine
from self_management.models import (
    DEFAULT_DEPARTMENTS,
    DeleteApprovalRecord,
    DeleteRequestStatus,
    DepartmentId,
    DepartmentState,
    DepartmentStatus,
    MutationResult,
    ServiceHealthSnapshot,
    ServiceHealthStatus,
)
from self_management.store import SelfManagementStore
from self_management.working_copy import WorkingCopyPipeline

__all__ = [
    "AazControlServer",
    "AutoBuilder",
    "AutoInstaller",
    "BackupError",
    "BackupManager",
    "DEFAULT_DEPARTMENTS",
    "DeleteApprovalError",
    "DeleteApprovalGate",
    "DeleteApprovalRecord",
    "DeleteRequestStatus",
    "DepartmentId",
    "DepartmentState",
    "DepartmentStatus",
    "DependencyManager",
    "MutationResult",
    "SelfHealMonitor",
    "SelfManagementStore",
    "SelfRepairEngine",
    "ServiceHealthSnapshot",
    "ServiceHealthStatus",
    "TestEngine",
    "WorkingCopyPipeline",
]
