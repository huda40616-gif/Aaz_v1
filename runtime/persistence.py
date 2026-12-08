"""Persistence SQLite untuk task, approval, dan prepared action.

Database yang digunakan adalah database proyek yang sudah dikonfigurasi
(``Settings.database``). Tidak ada database kedua. Data yang berpotensi
sensitif (isi file, prompt mentah) tidak disimpan; argumen disimpan hanya
sebagai fingerprint dan ringkasan yang telah diredaksi.
"""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any, Iterator

from security.redaction import redact_value


SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS tasks (
        task_id TEXT PRIMARY KEY,
        description TEXT NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        result TEXT,
        parent_task_id TEXT,
        attempts INTEGER NOT NULL DEFAULT 0,
        max_retries INTEGER NOT NULL DEFAULT 0,
        metadata_json TEXT NOT NULL DEFAULT '{}',
        recovery_reason TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS approvals (
        approval_id TEXT PRIMARY KEY,
        task_id TEXT,
        tool TEXT NOT NULL,
        reason TEXT NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL,
        decided_at TEXT,
        expires_at TEXT NOT NULL,
        consumed_at TEXT,
        fingerprint TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS prepared_actions (
        approval_id TEXT PRIMARY KEY,
        task_id TEXT NOT NULL,
        tool TEXT NOT NULL,
        arguments_summary_json TEXT NOT NULL,
        fingerprint TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_json(value: Any) -> str:
    try:
        safe = redact_value(value, max_string=500)
        return json.dumps(
            safe,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
    except (TypeError, ValueError):
        return "{}"


class PersistenceError(ValueError):
    """Database persistence tidak dapat digunakan."""


class PersistenceStore:
    """Akses SQLite dengan transaksi eksplisit dan lock proses."""

    def __init__(self, database: Path | str) -> None:
        self.database = (
            str(database)
            if str(database) == ":memory:"
            else str(Path(database))
        )

        if self.database != ":memory:":
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)

        self._lock = Lock()
        self._initialize()

        if self.database != ":memory:":
            try:
                os.chmod(self.database, 0o600)
            except OSError:
                pass

    @classmethod
    def in_memory(cls) -> "PersistenceStore":
        return cls(":memory:")

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database,
            timeout=5.0,
            check_same_thread=False,
        )
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._lock:
            connection = self._connect()
            try:
                for statement in SCHEMA:
                    connection.execute(statement)
                connection.commit()
            finally:
                connection.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            connection = self._connect()
            try:
                connection.execute("BEGIN IMMEDIATE")
                yield connection
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                connection.close()

    # ------------------------------------------------------------------
    # Task
    # ------------------------------------------------------------------
    def save_task(self, task) -> None:
        payload = (
            task.id,
            redact_value(task.description, max_string=2000),
            task.status.value,
            task.created_at,
            task.updated_at,
            redact_value(task.result, max_string=1000)
            if task.result is not None
            else None,
            task.parent_task_id,
            int(task.attempts),
            int(task.max_retries),
            _safe_json(task.metadata),
            getattr(task, "recovery_reason", None),
        )

        with self.transaction() as connection:
            connection.execute(
                "INSERT INTO tasks(task_id, description, status, created_at, "
                "updated_at, result, parent_task_id, attempts, max_retries, "
                "metadata_json, recovery_reason) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(task_id) DO UPDATE SET "
                "status = excluded.status, updated_at = excluded.updated_at, "
                "result = excluded.result, attempts = excluded.attempts, "
                "metadata_json = excluded.metadata_json, "
                "recovery_reason = excluded.recovery_reason",
                payload,
            )

    def load_tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            connection = self._connect()
            try:
                rows = connection.execute(
                    "SELECT * FROM tasks ORDER BY created_at ASC"
                ).fetchall()
            finally:
                connection.close()
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Approval dan prepared action
    # ------------------------------------------------------------------
    def save_approval(self, approval, *, task_id: str | None, tool: str,
                      fingerprint: str, expires_at: str) -> None:
        with self.transaction() as connection:
            connection.execute(
                "INSERT INTO approvals(approval_id, task_id, tool, reason, "
                "status, created_at, decided_at, expires_at, consumed_at, "
                "fingerprint) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(approval_id) DO UPDATE SET "
                "status = excluded.status, "
                "decided_at = excluded.decided_at, "
                "consumed_at = excluded.consumed_at, "
                "expires_at = excluded.expires_at",
                (
                    approval.id,
                    task_id,
                    tool,
                    redact_value(approval.reason, max_string=2000),
                    approval.status.value,
                    approval.created_at,
                    approval.decided_at,
                    expires_at,
                    getattr(approval, "consumed_at", None),
                    fingerprint,
                ),
            )

    def save_prepared_action(
        self,
        approval_id: str,
        task_id: str,
        tool: str,
        arguments: dict,
        fingerprint: str,
    ) -> None:
        summary = {
            "keys": sorted(str(key) for key in arguments),
            "path": redact_value(arguments.get("path", ""), max_string=500),
            "content_bytes": (
                len(str(arguments.get("content", "")).encode("utf-8"))
                if "content" in arguments
                else None
            ),
        }
        with self.transaction() as connection:
            connection.execute(
                "INSERT INTO prepared_actions(approval_id, task_id, tool, "
                "arguments_summary_json, fingerprint, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(approval_id) DO UPDATE SET "
                "arguments_summary_json = excluded.arguments_summary_json, "
                "fingerprint = excluded.fingerprint",
                (
                    approval_id,
                    task_id,
                    tool,
                    _safe_json(summary),
                    fingerprint,
                    _now(),
                ),
            )

    def load_approvals(self) -> list[dict[str, Any]]:
        with self._lock:
            connection = self._connect()
            try:
                rows = connection.execute(
                    "SELECT * FROM approvals ORDER BY created_at ASC"
                ).fetchall()
            finally:
                connection.close()
        return [dict(row) for row in rows]

    def load_prepared_actions(self) -> list[dict[str, Any]]:
        with self._lock:
            connection = self._connect()
            try:
                rows = connection.execute(
                    "SELECT * FROM prepared_actions ORDER BY created_at ASC"
                ).fetchall()
            finally:
                connection.close()
        return [dict(row) for row in rows]

    def update_approval_status(
        self,
        approval_id: str,
        status: str,
        *,
        decided_at: str | None = None,
        consumed_at: str | None = None,
    ) -> None:
        with self.transaction() as connection:
            connection.execute(
                "UPDATE approvals SET status = ?, "
                "decided_at = COALESCE(?, decided_at), "
                "consumed_at = COALESCE(?, consumed_at) "
                "WHERE approval_id = ?",
                (status, decided_at, consumed_at, approval_id),
            )

    def expire_pending_approvals(self, now: str | None = None) -> int:
        stamp = now or _now()
        with self.transaction() as connection:
            cursor = connection.execute(
                "UPDATE approvals SET status = 'expired' "
                "WHERE status = 'pending' AND expires_at < ?",
                (stamp,),
            )
            return cursor.rowcount


def default_database_path() -> Path:
    """Database proyek tunggal yang dipakai runtime aplikasi."""
    return Path(__file__).resolve().parent.parent / "data" / "agentic_ai_zero.sqlite3"
