"""Gerbang persetujuan tindakan Agentic AI Zero.

Approval dapat dipersistenkan. Approval yang sudah dipakai tidak dapat
dipakai ulang, approval kedaluwarsa ditolak, dan approval ``approved`` yang
belum dipakai sebelum restart diubah menjadi ``expired`` agar tidak menjadi
persetujuan otomatis untuk eksekusi baru.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from threading import RLock
from uuid import uuid4

from security.redaction import redact_value


DEFAULT_APPROVAL_TTL_SECONDS = 3600


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ApprovalError(ValueError):
    """Kesalahan proses persetujuan."""


@dataclass(slots=True)
class ApprovalRequest:
    action: str
    reason: str
    id: str = field(default_factory=lambda: str(uuid4()))
    status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: str = field(default_factory=lambda: _now())
    decided_at: str | None = None
    task_id: str | None = None
    tool: str | None = None
    fingerprint: str = ""
    expires_at: str = field(
        default_factory=lambda: _now_after(DEFAULT_APPROVAL_TTL_SECONDS)
    )
    consumed_at: str | None = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _now_after(seconds: int) -> str:
    return (
        datetime.now(timezone.utc) + timedelta(seconds=seconds)
    ).isoformat()


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _expired(approval: ApprovalRequest, now: datetime | None = None) -> bool:
    expires = _parse(approval.expires_at)
    if expires is None:
        return True
    return (now or datetime.now(timezone.utc)) >= expires


class ApprovalManager:
    """Mengelola permintaan dan keputusan persetujuan."""

    def __init__(
        self,
        store=None,
        *,
        recover: bool = True,
        ttl_seconds: int = DEFAULT_APPROVAL_TTL_SECONDS,
    ) -> None:
        if (
            not isinstance(ttl_seconds, int)
            or isinstance(ttl_seconds, bool)
            or not 1 <= ttl_seconds <= 24 * 3600
        ):
            raise ApprovalError("TTL approval tidak valid.")

        self.ttl_seconds = ttl_seconds
        self._requests: dict[str, ApprovalRequest] = {}
        self._store = store
        self._lock = RLock()

        if self._store is not None and recover:
            self._load_from_store()

    def _load_from_store(self) -> None:
        self._store.expire_pending_approvals()

        for row in self._store.load_approvals():
            try:
                status = ApprovalStatus(row["status"])
            except (ValueError, KeyError):
                status = ApprovalStatus.EXPIRED

            approval = ApprovalRequest(
                action=row.get("tool") or "unknown",
                reason=row.get("reason") or "[REDACTED]",
                id=row["approval_id"],
                status=status,
                created_at=row.get("created_at") or _now(),
                decided_at=row.get("decided_at"),
                task_id=row.get("task_id"),
                tool=row.get("tool"),
                fingerprint=row.get("fingerprint") or "",
                expires_at=row.get("expires_at") or _now(),
                consumed_at=row.get("consumed_at"),
            )

            # Approval approved yang belum dipakai sebelum restart tidak
            # boleh otomatis berlaku untuk eksekusi baru.
            if approval.status == ApprovalStatus.APPROVED and not approval.consumed_at:
                approval.status = ApprovalStatus.EXPIRED
                approval.decided_at = approval.decided_at or _now()
                self._store.update_approval_status(
                    approval.id,
                    ApprovalStatus.EXPIRED.value,
                    decided_at=approval.decided_at,
                )
            elif _expired(approval) and approval.status == ApprovalStatus.PENDING:
                approval.status = ApprovalStatus.EXPIRED
                self._store.update_approval_status(
                    approval.id,
                    ApprovalStatus.EXPIRED.value,
                    decided_at=_now(),
                )

            self._requests[approval.id] = approval

    def request(
        self,
        action: str,
        reason: str,
        *,
        task_id: str | None = None,
        tool: str | None = None,
        fingerprint: str = "",
        ttl_seconds: int | None = None,
    ) -> ApprovalRequest:
        action = action.strip()
        reason = reason.strip()

        if not action or not reason:
            raise ApprovalError("Tindakan dan alasan wajib diisi.")

        if len(action) > 200 or len(reason) > 2000:
            raise ApprovalError("Permintaan terlalu panjang.")

        ttl = self.ttl_seconds if ttl_seconds is None else ttl_seconds

        approval = ApprovalRequest(
            action=redact_value(action, max_string=200),
            reason=reason,
            task_id=task_id,
            tool=tool or action,
            fingerprint=fingerprint,
            expires_at=_now_after(ttl),
        )
        self._requests[approval.id] = approval

        if self._store is not None:
            self._store.save_approval(
                approval,
                task_id=task_id,
                tool=approval.tool or action,
                fingerprint=fingerprint,
                expires_at=approval.expires_at,
            )

        return approval

    def get(self, approval_id: str) -> ApprovalRequest:
        approval = self._requests.get(approval_id)

        if approval is None:
            raise ApprovalError("Permintaan persetujuan tidak ditemukan.")

        return approval

    def decide(
        self,
        approval_id: str,
        decision: ApprovalStatus,
    ) -> ApprovalRequest:
        if decision not in {
            ApprovalStatus.APPROVED,
            ApprovalStatus.REJECTED,
        }:
            raise ApprovalError("Keputusan tidak valid.")

        with self._lock:
            approval = self.get(approval_id)

            if approval.status == ApprovalStatus.EXPIRED or _expired(approval):
                if approval.status != ApprovalStatus.EXPIRED:
                    approval.status = ApprovalStatus.EXPIRED
                    approval.decided_at = _now()
                    if self._store is not None:
                        self._store.update_approval_status(
                            approval.id,
                            ApprovalStatus.EXPIRED.value,
                            decided_at=approval.decided_at,
                        )
                raise ApprovalError("Permintaan persetujuan sudah kedaluwarsa.")

            if approval.status != ApprovalStatus.PENDING:
                raise ApprovalError("Permintaan sudah memiliki keputusan.")

            approval.status = decision
            approval.decided_at = _now()

            if self._store is not None:
                self._store.update_approval_status(
                    approval.id,
                    decision.value,
                    decided_at=approval.decided_at,
                )

            return approval

    def require_approved(self, approval_id: str) -> None:
        approval = self.get(approval_id)

        if approval.consumed_at is not None:
            raise ApprovalError("Persetujuan sudah pernah digunakan.")

        if approval.status == ApprovalStatus.EXPIRED or _expired(approval):
            raise ApprovalError("Persetujuan sudah kedaluwarsa.")

        if approval.status != ApprovalStatus.APPROVED:
            raise ApprovalError(
                "Tindakan diblokir: persetujuan belum diberikan."
            )

    def consume(self, approval_id: str) -> ApprovalRequest:
        """Tandai approval terpakai secara atomik dan persisten."""
        with self._lock:
            self.require_approved(approval_id)
            approval = self.get(approval_id)
            approval.consumed_at = _now()

            if self._store is not None:
                self._store.update_approval_status(
                    approval.id,
                    approval.status.value,
                    consumed_at=approval.consumed_at,
                )

            return approval

    def list_requests(self) -> list[ApprovalRequest]:
        return list(self._requests.values())
