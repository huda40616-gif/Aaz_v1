"""Delete Approval Gate (Hard Guardrail): Dilarang keras menghapus tanpa persetujuan Owner."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from uuid import uuid4

from security.path_guard import PathGuardError, WorkspaceGuard
from self_management.models import (
    DeleteApprovalRecord,
    DeleteRequestStatus,
    DepartmentId,
    DepartmentStatus,
    utc_now_iso,
)
from self_management.store import SelfManagementStore


class DeleteApprovalError(PermissionError):
    """Dilempar ketika penghapusan ditolak atau belum disetujui Owner."""


class DeleteApprovalGate:
    """Mencegat setiap permintaan penghapusan dan menyimpannya ke antrean PENDING_OWNER_APPROVAL."""

    def __init__(self, store: SelfManagementStore, allowed_root: Path | str) -> None:
        self.store = store
        self.guard = WorkspaceGuard(Path(allowed_root))

    def _resolve_target(self, target_path: str) -> Path:
        raw = str(target_path).strip()
        if not raw:
            raise DeleteApprovalError("Path target penghapusan wajib diisi.")
        candidate = Path(raw)
        if candidate.is_absolute():
            rel = candidate.resolve(strict=False)
            root = self.guard.root.resolve(strict=False)
            if rel == root:
                raise DeleteApprovalError("Dilarang menghapus direktori akar kerja.")
            try:
                rel_to_root = rel.relative_to(root)
            except ValueError as exc:
                raise DeleteApprovalError(
                    "Path penghapusan di luar batas direktori yang diizinkan."
                ) from exc
            return self.guard.resolve(str(rel_to_root))
        try:
            resolved = self.guard.resolve(raw)
        except PathGuardError as exc:
            raise DeleteApprovalError(str(exc)) from exc
        if resolved == self.guard.root:
            raise DeleteApprovalError("Dilarang menghapus direktori akar kerja.")
        return resolved

    @staticmethod
    def _fingerprint(resolved_path: Path, reason: str) -> str:
        payload = f"{resolved_path}|{reason.strip()}".encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def propose_delete(
        self,
        target_path: str,
        reason: str,
        *,
        requested_by: str = "self_management",
    ) -> DeleteApprovalRecord:
        """Catat permintaan penghapusan TANPA mengeksekusi penghapusan."""
        clean_reason = reason.strip()
        if not clean_reason:
            raise DeleteApprovalError("Alasan penghapusan wajib diisi.")

        resolved = self._resolve_target(target_path)
        record = DeleteApprovalRecord(
            request_id=str(uuid4()),
            target_path=str(resolved),
            reason=clean_reason,
            requested_by=requested_by.strip() or "self_management",
            status=DeleteRequestStatus.PENDING_OWNER_APPROVAL,
            fingerprint=self._fingerprint(resolved, clean_reason),
        )
        self.store.save_delete_approval(record)
        self.store.update_department(
            DepartmentId.QUALITY,
            DepartmentStatus.ACTIVE,
            current_task=f"Menahan penghapusan {resolved.name} di gerbang persetujuan Owner.",
        )
        self.store.append_audit(
            component="DeleteApprovalGate",
            action="propose_delete",
            outcome="PENDING_OWNER_APPROVAL",
            details=f"Permintaan hapus dicatat untuk {resolved} ({clean_reason}).",
        )
        return record

    def approve_delete(self, request_id: str, owner_id: str = "owner") -> DeleteApprovalRecord:
        record = self.store.get_delete_approval(request_id)
        if record is None:
            raise DeleteApprovalError("Permintaan penghapusan tidak ditemukan.")
        if record.status != DeleteRequestStatus.PENDING_OWNER_APPROVAL:
            raise DeleteApprovalError(
                f"Permintaan tidak dapat disetujui dari status {record.status.value}."
            )
        record.status = DeleteRequestStatus.APPROVED
        record.decided_at = utc_now_iso()
        record.decided_by = owner_id.strip() or "owner"
        self.store.save_delete_approval(record)
        self.store.append_audit(
            component="DeleteApprovalGate",
            action="approve_delete",
            outcome="APPROVED",
            details=f"Owner menyetujui penghapusan {record.target_path} (id={record.request_id}).",
        )
        return record

    def reject_delete(self, request_id: str, owner_id: str = "owner") -> DeleteApprovalRecord:
        record = self.store.get_delete_approval(request_id)
        if record is None:
            raise DeleteApprovalError("Permintaan penghapusan tidak ditemukan.")
        if record.status not in {
            DeleteRequestStatus.PENDING_OWNER_APPROVAL,
            DeleteRequestStatus.APPROVED,
        }:
            raise DeleteApprovalError(
                f"Permintaan tidak dapat ditolak dari status {record.status.value}."
            )
        record.status = DeleteRequestStatus.REJECTED
        record.decided_at = utc_now_iso()
        record.decided_by = owner_id.strip() or "owner"
        self.store.save_delete_approval(record)
        self.store.append_audit(
            component="DeleteApprovalGate",
            action="reject_delete",
            outcome="REJECTED",
            details=f"Owner menolak penghapusan {record.target_path} (id={record.request_id}).",
        )
        return record

    def execute_approved_delete(self, request_id: str) -> DeleteApprovalRecord:
        """Hanya menghapus jika status == APPROVED dan path masih terkonfinasi."""
        record = self.store.get_delete_approval(request_id)
        if record is None:
            raise DeleteApprovalError("Permintaan penghapusan tidak ditemukan.")
        if record.status != DeleteRequestStatus.APPROVED:
            self.store.append_audit(
                component="DeleteApprovalGate",
                action="execute_delete_blocked",
                outcome="BLOCKED",
                details=f"Eksekusi hapus diblokir untuk status {record.status.value} (id={request_id}).",
            )
            raise DeleteApprovalError(
                "Penghapusan diblokir oleh Delete Approval Gate: wajib berstatus APPROVED."
            )

        resolved = self._resolve_target(record.target_path)
        if resolved.is_symlink() or resolved.is_file():
            resolved.unlink()
        elif resolved.is_dir():
            shutil.rmtree(resolved)
        elif not resolved.exists():
            raise DeleteApprovalError("Target penghapusan tidak ditemukan di disk.")

        record.status = DeleteRequestStatus.EXECUTED
        record.executed_at = utc_now_iso()
        self.store.save_delete_approval(record)
        self.store.append_audit(
            component="DeleteApprovalGate",
            action="execute_approved_delete",
            outcome="EXECUTED",
            details=f"Target dihapus setelah persetujuan Owner: {resolved} (id={record.request_id}).",
        )
        return record
