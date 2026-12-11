"""Penyimpanan SQLite AAZ v2 di atas database tunggal data/agentic_ai_zero.sqlite3."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Any, Iterator
from uuid import uuid4

from runtime.persistence import default_database_path
from security.redaction import redact_text
from self_management.models import (
    DEFAULT_DEPARTMENTS,
    DeleteApprovalRecord,
    DeleteRequestStatus,
    DepartmentId,
    DepartmentState,
    DepartmentStatus,
    ServiceHealthSnapshot,
    ServiceHealthStatus,
    utc_now_iso,
)


V2_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS delete_approvals (
        request_id TEXT PRIMARY KEY,
        target_path TEXT NOT NULL,
        reason TEXT NOT NULL,
        requested_by TEXT NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL,
        decided_at TEXT,
        executed_at TEXT,
        decided_by TEXT,
        fingerprint TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS department_states (
        department_id TEXT PRIMARY KEY,
        display_name TEXT NOT NULL,
        mapped_agents TEXT NOT NULL,
        status TEXT NOT NULL,
        current_task TEXT NOT NULL DEFAULT '',
        last_error TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS service_health_states (
        service_id TEXT PRIMARY KEY,
        endpoint TEXT NOT NULL,
        status TEXT NOT NULL,
        latency_ms INTEGER NOT NULL DEFAULT 0,
        auto_heal_count INTEGER NOT NULL DEFAULT 0,
        last_checked_at TEXT NOT NULL,
        last_healed_at TEXT,
        detail TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS self_management_audit (
        entry_id TEXT PRIMARY KEY,
        ts TEXT NOT NULL,
        component TEXT NOT NULL,
        action TEXT NOT NULL,
        outcome TEXT NOT NULL,
        details_redacted TEXT NOT NULL
    )
    """,
)


class SelfManagementStore:
    """Mengelola tabel AAZ v2 dalam data/agentic_ai_zero.sqlite3 dengan query berparameter."""

    def __init__(self, database: Path | str | None = None) -> None:
        resolved = default_database_path() if database is None else database
        self.database = ":memory:" if str(resolved) == ":memory:" else str(Path(resolved))
        if self.database != ":memory:":
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        self._memory_conn: sqlite3.Connection | None = (
            sqlite3.connect(":memory:", check_same_thread=False)
            if self.database == ":memory:"
            else None
        )
        if self._memory_conn is not None:
            self._memory_conn.row_factory = sqlite3.Row
        self._initialize()
        if self.database != ":memory:":
            try:
                os.chmod(self.database, 0o600)
            except OSError:
                pass

    def _connect(self) -> tuple[sqlite3.Connection, bool]:
        if self._memory_conn is not None:
            return self._memory_conn, False
        conn = sqlite3.connect(self.database, timeout=5.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn, True

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn, should_close = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                if should_close:
                    conn.close()

    def _initialize(self) -> None:
        with self.transaction() as conn:
            for ddl in V2_SCHEMA:
                conn.execute(ddl)
            for dept in DEFAULT_DEPARTMENTS:
                conn.execute(
                    "INSERT OR IGNORE INTO department_states("
                    "department_id, display_name, mapped_agents, status, "
                    "current_task, last_error, updated_at"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        dept.department_id.value,
                        dept.display_name,
                        dept.mapped_agents,
                        dept.status.value,
                        dept.current_task,
                        dept.last_error,
                        dept.updated_at,
                    ),
                )

    # ------------------------------------------------------------------
    # Audit Log (Selalu Diredaksi)
    # ------------------------------------------------------------------
    def append_audit(
        self,
        component: str,
        action: str,
        outcome: str,
        details: str,
    ) -> str:
        entry_id = str(uuid4())
        ts = utc_now_iso()
        redacted_details = redact_text(details, max_string=1000)
        redacted_component = redact_text(component, max_string=120)
        redacted_action = redact_text(action, max_string=120)
        redacted_outcome = redact_text(outcome, max_string=60)
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO self_management_audit("
                "entry_id, ts, component, action, outcome, details_redacted"
                ") VALUES (?, ?, ?, ?, ?, ?)",
                (
                    entry_id,
                    ts,
                    redacted_component,
                    redacted_action,
                    redacted_outcome,
                    redacted_details,
                ),
            )
        return entry_id

    def list_audit(self, limit: int = 100) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 500))
        with self._lock:
            conn, should_close = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM self_management_audit ORDER BY ts DESC LIMIT ?",
                    (safe_limit,),
                ).fetchall()
            finally:
                if should_close:
                    conn.close()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Status 6 Departemen
    # ------------------------------------------------------------------
    def update_department(
        self,
        department_id: DepartmentId,
        status: DepartmentStatus,
        *,
        current_task: str = "",
        last_error: str = "",
    ) -> DepartmentState:
        now = utc_now_iso()
        safe_task = redact_text(current_task, max_string=400)
        safe_error = redact_text(last_error, max_string=400)
        with self.transaction() as conn:
            conn.execute(
                "UPDATE department_states SET status = ?, current_task = ?, "
                "last_error = ?, updated_at = ? WHERE department_id = ?",
                (status.value, safe_task, safe_error, now, department_id.value),
            )
            row = conn.execute(
                "SELECT * FROM department_states WHERE department_id = ?",
                (department_id.value,),
            ).fetchone()
        if row is None:
            raise KeyError(f"Departemen tidak ditemukan: {department_id.value}")
        return DepartmentState(
            department_id=DepartmentId(row["department_id"]),
            display_name=row["display_name"],
            mapped_agents=row["mapped_agents"],
            status=DepartmentStatus(row["status"]),
            current_task=row["current_task"],
            last_error=row["last_error"],
            updated_at=row["updated_at"],
        )

    def list_departments(self) -> list[DepartmentState]:
        order_map = {dept.department_id.value: idx for idx, dept in enumerate(DEFAULT_DEPARTMENTS)}
        with self._lock:
            conn, should_close = self._connect()
            try:
                rows = conn.execute("SELECT * FROM department_states").fetchall()
            finally:
                if should_close:
                    conn.close()
        items = [
            DepartmentState(
                department_id=DepartmentId(row["department_id"]),
                display_name=row["display_name"],
                mapped_agents=row["mapped_agents"],
                status=DepartmentStatus(row["status"]),
                current_task=row["current_task"],
                last_error=row["last_error"],
                updated_at=row["updated_at"],
            )
            for row in rows
        ]
        return sorted(items, key=lambda item: order_map.get(item.department_id.value, 99))

    # ------------------------------------------------------------------
    # Status Layanan & Auto-Heal
    # ------------------------------------------------------------------
    def upsert_service_health(self, snapshot: ServiceHealthSnapshot) -> None:
        safe_detail = redact_text(snapshot.detail, max_string=500)
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO service_health_states("
                "service_id, endpoint, status, latency_ms, auto_heal_count, "
                "last_checked_at, last_healed_at, detail"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(service_id) DO UPDATE SET "
                "endpoint = excluded.endpoint, "
                "status = excluded.status, "
                "latency_ms = excluded.latency_ms, "
                "auto_heal_count = excluded.auto_heal_count, "
                "last_checked_at = excluded.last_checked_at, "
                "last_healed_at = COALESCE(excluded.last_healed_at, service_health_states.last_healed_at), "
                "detail = excluded.detail",
                (
                    snapshot.service_id,
                    snapshot.endpoint,
                    snapshot.status.value,
                    int(snapshot.latency_ms),
                    int(snapshot.auto_heal_count),
                    snapshot.last_checked_at,
                    snapshot.last_healed_at,
                    safe_detail,
                ),
            )

    def get_service_health(self, service_id: str) -> ServiceHealthSnapshot | None:
        with self._lock:
            conn, should_close = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM service_health_states WHERE service_id = ?",
                    (service_id,),
                ).fetchone()
            finally:
                if should_close:
                    conn.close()
        if row is None:
            return None
        return ServiceHealthSnapshot(
            service_id=row["service_id"],
            endpoint=row["endpoint"],
            status=ServiceHealthStatus(row["status"]),
            latency_ms=int(row["latency_ms"]),
            auto_heal_count=int(row["auto_heal_count"]),
            last_checked_at=row["last_checked_at"],
            last_healed_at=row["last_healed_at"],
            detail=row["detail"],
        )

    def list_service_health(self) -> list[ServiceHealthSnapshot]:
        with self._lock:
            conn, should_close = self._connect()
            try:
                rows = conn.execute(
                    "SELECT * FROM service_health_states ORDER BY service_id ASC"
                ).fetchall()
            finally:
                if should_close:
                    conn.close()
        return [
            ServiceHealthSnapshot(
                service_id=row["service_id"],
                endpoint=row["endpoint"],
                status=ServiceHealthStatus(row["status"]),
                latency_ms=int(row["latency_ms"]),
                auto_heal_count=int(row["auto_heal_count"]),
                last_checked_at=row["last_checked_at"],
                last_healed_at=row["last_healed_at"],
                detail=row["detail"],
            )
            for row in rows
        ]

    # ------------------------------------------------------------------
    # Antrean Delete Approval Gate
    # ------------------------------------------------------------------
    def save_delete_approval(self, record: DeleteApprovalRecord) -> None:
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO delete_approvals("
                "request_id, target_path, reason, requested_by, status, "
                "created_at, decided_at, executed_at, decided_by, fingerprint"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(request_id) DO UPDATE SET "
                "status = excluded.status, "
                "decided_at = excluded.decided_at, "
                "executed_at = excluded.executed_at, "
                "decided_by = excluded.decided_by",
                (
                    record.request_id,
                    record.target_path[:500],
                    redact_text(record.reason, max_string=1000),
                    redact_text(record.requested_by, max_string=120),
                    record.status.value,
                    record.created_at,
                    record.decided_at,
                    record.executed_at,
                    record.decided_by,
                    record.fingerprint,
                ),
            )

    def get_delete_approval(self, request_id: str) -> DeleteApprovalRecord | None:
        with self._lock:
            conn, should_close = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM delete_approvals WHERE request_id = ?",
                    (request_id,),
                ).fetchone()
            finally:
                if should_close:
                    conn.close()
        if row is None:
            return None
        return DeleteApprovalRecord(
            request_id=row["request_id"],
            target_path=row["target_path"],
            reason=row["reason"],
            requested_by=row["requested_by"],
            status=DeleteRequestStatus(row["status"]),
            created_at=row["created_at"],
            decided_at=row["decided_at"],
            executed_at=row["executed_at"],
            decided_by=row["decided_by"],
            fingerprint=row["fingerprint"],
        )

    def list_delete_approvals(
        self,
        status: DeleteRequestStatus | None = None,
    ) -> list[DeleteApprovalRecord]:
        with self._lock:
            conn, should_close = self._connect()
            try:
                if status is None:
                    rows = conn.execute(
                        "SELECT * FROM delete_approvals ORDER BY created_at DESC"
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM delete_approvals WHERE status = ? ORDER BY created_at DESC",
                        (status.value,),
                    ).fetchall()
            finally:
                if should_close:
                    conn.close()
        return [
            DeleteApprovalRecord(
                request_id=row["request_id"],
                target_path=row["target_path"],
                reason=row["reason"],
                requested_by=row["requested_by"],
                status=DeleteRequestStatus(row["status"]),
                created_at=row["created_at"],
                decided_at=row["decided_at"],
                executed_at=row["executed_at"],
                decided_by=row["decided_by"],
                fingerprint=row["fingerprint"],
            )
            for row in rows
        ]
