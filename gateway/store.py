"""Persistence SQLite gateway: tasks, approvals, audit hash-chain.

Non-destruktif: hanya CREATE TABLE IF NOT EXISTS, tidak pernah DROP/DELETE
data lama. Audit bersifat append-only pada level aplikasi (tidak ada API
update/delete) dengan rantai hash yang dapat diverifikasi; ini bukan klaim
immutable terhadap penyerang yang punya akses tulis file database.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from security.redaction import redact_value

GENESIS = "0" * 64


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


class StoreError(ValueError):
    pass


class GatewayStore:
    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock, self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS gw_tasks(
                    id TEXT PRIMARY KEY, goal TEXT NOT NULL, department TEXT NOT NULL,
                    status TEXT NOT NULL, plan_json TEXT NOT NULL DEFAULT '[]',
                    action_json TEXT, result_json TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS gw_approvals(
                    id TEXT PRIMARY KEY, task_id TEXT, action_type TEXT NOT NULL,
                    fingerprint TEXT NOT NULL, payload_json TEXT NOT NULL,
                    reason TEXT NOT NULL DEFAULT '', risk TEXT NOT NULL DEFAULT '',
                    cost_idr INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL, created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL, decided_at TEXT, consumed_at TEXT);
                CREATE TABLE IF NOT EXISTS gw_audit(
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL,
                    actor TEXT NOT NULL, event TEXT NOT NULL, task_id TEXT,
                    approval_id TEXT, detail_json TEXT NOT NULL,
                    prev_hash TEXT NOT NULL, entry_hash TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS gw_device_state(
                    id INTEGER PRIMARY KEY CHECK(id=1),
                    accessibility_enabled INTEGER NOT NULL DEFAULT 0,
                    current_package TEXT, capabilities_json TEXT NOT NULL DEFAULT '[]',
                    app_version TEXT, trusted_until TEXT, updated_at TEXT);
                CREATE TABLE IF NOT EXISTS gw_agent_runs(
                    id TEXT PRIMARY KEY, goal TEXT NOT NULL, department TEXT NOT NULL,
                    status TEXT NOT NULL, iteration INTEGER NOT NULL DEFAULT 0,
                    max_iterations INTEGER NOT NULL DEFAULT 12,
                    plan_json TEXT NOT NULL DEFAULT '[]',
                    history_json TEXT NOT NULL DEFAULT '[]',
                    pending_device_action_id TEXT, summary TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS gw_device_actions(
                    id TEXT PRIMARY KEY, action_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL, status TEXT NOT NULL,
                    approval_id TEXT, result_json TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    claimed_at TEXT, completed_at TEXT);
                """
            )
        self.recover()

    def recover(self) -> dict[str, int]:
        """Restart aman: task RUNNING tidak pasti -> RECOVERY_REQUIRED;
        approval APPROVED belum terpakai -> EXPIRED (bukan persetujuan otomatis)."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE gw_tasks SET status='RECOVERY_REQUIRED', updated_at=? WHERE status='RUNNING'",
                (now_iso(),),
            )
            tasks = cur.rowcount
            cur = self._conn.execute(
                "UPDATE gw_approvals SET status='expired', decided_at=? "
                "WHERE status='approved' AND consumed_at IS NULL",
                (now_iso(),),
            )
            approvals = cur.rowcount
            # Aksi perangkat yang sudah diambil APK tetapi belum dilaporkan
            # hasilnya tidak pasti: jangan dijalankan ulang otomatis.
            cur = self._conn.execute(
                "UPDATE gw_device_actions SET status='RECOVERY_REQUIRED', updated_at=? "
                "WHERE status='DISPATCHED'",
                (now_iso(),),
            )
            device_actions = cur.rowcount
            cur = self._conn.execute(
                "UPDATE gw_agent_runs SET status='RECOVERY_REQUIRED', updated_at=? "
                "WHERE status IN ('RUNNING','WAITING_OBSERVATION','WAITING_APPROVAL')",
                (now_iso(),),
            )
            agent_runs = cur.rowcount
        if tasks or approvals or device_actions or agent_runs:
            self.audit("system", "recovery", detail={
                "tasks_recovery_required": tasks, "approvals_expired": approvals,
                "device_actions_recovery_required": device_actions,
                "agent_runs_recovery_required": agent_runs})
        return {"tasks_recovery_required": tasks, "approvals_expired": approvals,
                "device_actions_recovery_required": device_actions,
                "agent_runs_recovery_required": agent_runs}

    # --- audit ---------------------------------------------------------
    def audit(self, actor: str, event: str, *, task_id: str | None = None,
              approval_id: str | None = None, detail: dict[str, Any] | None = None) -> dict[str, Any]:
        safe = redact_value(detail or {}, max_string=1000)
        with self._lock:
            row = self._conn.execute(
                "SELECT entry_hash FROM gw_audit ORDER BY seq DESC LIMIT 1").fetchone()
            prev = row["entry_hash"] if row else GENESIS
            entry = {"ts": now_iso(), "actor": actor, "event": event, "task_id": task_id,
                     "approval_id": approval_id, "detail": safe, "prev_hash": prev}
            digest = hashlib.sha256(
                json.dumps(entry, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
            with self._conn:
                cur = self._conn.execute(
                    "INSERT INTO gw_audit(ts,actor,event,task_id,approval_id,detail_json,prev_hash,entry_hash)"
                    " VALUES(?,?,?,?,?,?,?,?)",
                    (entry["ts"], actor, event, task_id, approval_id,
                     json.dumps(safe, ensure_ascii=False), prev, digest))
            return {"seq": cur.lastrowid, **entry, "entry_hash": digest}

    def list_audit(self, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM gw_audit ORDER BY seq DESC LIMIT ?", (limit,)).fetchall()
        return [self._audit_row(r) for r in reversed(rows)]

    @staticmethod
    def _audit_row(r: sqlite3.Row) -> dict[str, Any]:
        return {"seq": r["seq"], "ts": r["ts"], "actor": r["actor"], "event": r["event"],
                "task_id": r["task_id"], "approval_id": r["approval_id"],
                "detail": json.loads(r["detail_json"]),
                "prev_hash": r["prev_hash"], "entry_hash": r["entry_hash"]}

    def verify_audit(self) -> dict[str, Any]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM gw_audit ORDER BY seq ASC").fetchall()
        prev = GENESIS
        for r in rows:
            entry = {"ts": r["ts"], "actor": r["actor"], "event": r["event"],
                     "task_id": r["task_id"], "approval_id": r["approval_id"],
                     "detail": json.loads(r["detail_json"]), "prev_hash": r["prev_hash"]}
            digest = hashlib.sha256(
                json.dumps(entry, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
            if r["prev_hash"] != prev or digest != r["entry_hash"]:
                return {"ok": False, "entries": len(rows), "broken_at_seq": r["seq"]}
            prev = r["entry_hash"]
        return {"ok": True, "entries": len(rows), "head_hash": prev}

    # --- tasks ---------------------------------------------------------
    def create_task(self, goal: str, department: str, plan: list, action: dict | None) -> dict[str, Any]:
        task_id = str(uuid4())
        ts = now_iso()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO gw_tasks(id,goal,department,status,plan_json,action_json,created_at,updated_at)"
                " VALUES(?,?,?,'RUNNING',?,?,?,?)",
                (task_id, goal, department, json.dumps(plan, ensure_ascii=False),
                 json.dumps(action, ensure_ascii=False) if action else None, ts, ts))
        return self.get_task(task_id)

    def update_task(self, task_id: str, status: str, result: dict | None = None) -> dict[str, Any]:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE gw_tasks SET status=?, result_json=?, updated_at=? WHERE id=?",
                (status, json.dumps(redact_value(result or {}), ensure_ascii=False), now_iso(), task_id))
        return self.get_task(task_id)

    def get_task(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            r = self._conn.execute("SELECT * FROM gw_tasks WHERE id=?", (task_id,)).fetchone()
        if r is None:
            raise StoreError("Task tidak ditemukan.")
        return {"id": r["id"], "goal": r["goal"], "department": r["department"],
                "status": r["status"], "plan": json.loads(r["plan_json"]),
                "action": json.loads(r["action_json"]) if r["action_json"] else None,
                "result": json.loads(r["result_json"]) if r["result_json"] else None,
                "created_at": r["created_at"], "updated_at": r["updated_at"]}

    def count_tasks(self) -> dict[str, int]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT status, COUNT(*) c FROM gw_tasks GROUP BY status").fetchall()
        return {r["status"]: r["c"] for r in rows}

    # --- approvals -----------------------------------------------------
    def create_approval(self, *, task_id: str | None, action: dict, fingerprint: str,
                        reason: str, risk: str, cost_idr: int, ttl_seconds: int = 900) -> dict[str, Any]:
        approval_id = str(uuid4())
        ts = datetime.now(timezone.utc)
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO gw_approvals(id,task_id,action_type,fingerprint,payload_json,reason,risk,"
                "cost_idr,status,created_at,expires_at) VALUES(?,?,?,?,?,?,?,?,'pending',?,?)",
                (approval_id, task_id, str(action.get("type", "")), fingerprint,
                 # payload disimpan lokal apa adanya agar fingerprint cocok;
                 # redaksi dilakukan saat respons API (server._send).
                 json.dumps(action, ensure_ascii=False), reason, risk, cost_idr,
                 ts.isoformat(), (ts + timedelta(seconds=ttl_seconds)).isoformat()))
        return self.get_approval(approval_id)

    def get_approval(self, approval_id: str) -> dict[str, Any]:
        with self._lock:
            r = self._conn.execute("SELECT * FROM gw_approvals WHERE id=?", (approval_id,)).fetchone()
        if r is None:
            raise StoreError("Approval tidak ditemukan.")
        return self._approval_row(r)

    @staticmethod
    def _approval_row(r: sqlite3.Row) -> dict[str, Any]:
        return {"id": r["id"], "task_id": r["task_id"], "action_type": r["action_type"],
                "fingerprint": r["fingerprint"], "payload": json.loads(r["payload_json"]),
                "reason": r["reason"], "risk": r["risk"], "cost_idr": r["cost_idr"],
                "status": r["status"], "created_at": r["created_at"],
                "expires_at": r["expires_at"], "decided_at": r["decided_at"],
                "consumed_at": r["consumed_at"]}

    def list_approvals(self, status: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if status:
                rows = self._conn.execute(
                    "SELECT * FROM gw_approvals WHERE status=? ORDER BY created_at", (status,)).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM gw_approvals ORDER BY created_at").fetchall()
        return [self._approval_row(r) for r in rows]

    def decide_approval(self, approval_id: str, approve: bool) -> dict[str, Any]:
        with self._lock:
            approval = self.get_approval(approval_id)
            if approval["status"] != "pending":
                raise StoreError("Approval sudah memiliki keputusan/status akhir.")
            expires = _parse(approval["expires_at"])
            if expires is None or datetime.now(timezone.utc) >= expires:
                with self._conn:
                    self._conn.execute(
                        "UPDATE gw_approvals SET status='expired', decided_at=? WHERE id=?",
                        (now_iso(), approval_id))
                raise StoreError("Approval sudah kedaluwarsa.")
            status = "approved" if approve else "rejected"
            with self._conn:
                self._conn.execute(
                    "UPDATE gw_approvals SET status=?, decided_at=? WHERE id=? AND status='pending'",
                    (status, now_iso(), approval_id))
        return self.get_approval(approval_id)

    def consume_approval(self, approval_id: str, fingerprint: str) -> dict[str, Any]:
        """Single-use + revalidasi fingerprint & TTL tepat sebelum eksekusi."""
        with self._lock:
            approval = self.get_approval(approval_id)
            if approval["consumed_at"] is not None or approval["status"] == "consumed":
                raise StoreError("Approval sudah pernah digunakan.")
            if approval["status"] != "approved":
                raise StoreError("Approval belum disetujui Owner.")
            expires = _parse(approval["expires_at"])
            if expires is None or datetime.now(timezone.utc) >= expires:
                raise StoreError("Approval sudah kedaluwarsa.")
            if approval["fingerprint"] != fingerprint:
                raise StoreError("Fingerprint approval tidak cocok dengan tindakan.")
            with self._conn:
                cur = self._conn.execute(
                    "UPDATE gw_approvals SET status='consumed', consumed_at=? "
                    "WHERE id=? AND status='approved' AND consumed_at IS NULL",
                    (now_iso(), approval_id))
                if cur.rowcount != 1:
                    raise StoreError("Approval sudah pernah digunakan.")
        return self.get_approval(approval_id)

    # --- device control --------------------------------------------------
    def register_device(self, *, accessibility_enabled: bool,
                        current_package: str | None, capabilities: list,
                        app_version: str | None) -> dict[str, Any]:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO gw_device_state(id,accessibility_enabled,current_package,"
                "capabilities_json,app_version,updated_at) VALUES(1,?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET accessibility_enabled=excluded.accessibility_enabled,"
                "current_package=excluded.current_package,capabilities_json=excluded.capabilities_json,"
                "app_version=excluded.app_version,updated_at=excluded.updated_at",
                (1 if accessibility_enabled else 0, current_package,
                 json.dumps(capabilities, ensure_ascii=False), app_version, now_iso()))
        return self.device_state()

    def device_state(self) -> dict[str, Any]:
        with self._lock:
            r = self._conn.execute("SELECT * FROM gw_device_state WHERE id=1").fetchone()
            counts = self._conn.execute(
                "SELECT status, COUNT(*) c FROM gw_device_actions GROUP BY status").fetchall()
        trusted_until = r["trusted_until"] if r else None
        parsed = _parse(trusted_until)
        return {
            "registered": r is not None,
            "accessibility_enabled": bool(r["accessibility_enabled"]) if r else False,
            "current_package": r["current_package"] if r else None,
            "capabilities": json.loads(r["capabilities_json"]) if r else [],
            "app_version": r["app_version"] if r else None,
            "last_seen_at": r["updated_at"] if r else None,
            "trusted_session": {
                "active": bool(parsed and datetime.now(timezone.utc) < parsed),
                "until": trusted_until,
            },
            "action_counts": {row["status"]: row["c"] for row in counts},
        }

    def set_trusted_until(self, until_iso: str | None) -> dict[str, Any]:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO gw_device_state(id,trusted_until,updated_at) VALUES(1,?,?) "
                "ON CONFLICT(id) DO UPDATE SET trusted_until=excluded.trusted_until",
                (until_iso, now_iso()))
        return self.device_state()

    def create_device_action(self, action: dict, status: str) -> dict[str, Any]:
        action_id = str(uuid4())
        ts = now_iso()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO gw_device_actions(id,action_type,payload_json,status,created_at,updated_at)"
                " VALUES(?,?,?,?,?,?)",
                (action_id, str(action.get("type", "")),
                 json.dumps(action, ensure_ascii=False), status, ts, ts))
        return self.get_device_action(action_id)

    @staticmethod
    def _device_action_row(r: sqlite3.Row) -> dict[str, Any]:
        return {"id": r["id"], "type": r["action_type"],
                "payload": json.loads(r["payload_json"]), "status": r["status"],
                "approval_id": r["approval_id"],
                "result": json.loads(r["result_json"]) if r["result_json"] else None,
                "created_at": r["created_at"], "updated_at": r["updated_at"],
                "claimed_at": r["claimed_at"], "completed_at": r["completed_at"]}

    def get_device_action(self, action_id: str) -> dict[str, Any]:
        with self._lock:
            r = self._conn.execute(
                "SELECT * FROM gw_device_actions WHERE id=?", (action_id,)).fetchone()
        if r is None:
            raise StoreError("Aksi perangkat tidak ditemukan.")
        return self._device_action_row(r)

    def list_device_actions(self, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM gw_device_actions ORDER BY created_at DESC LIMIT ?",
                (limit,)).fetchall()
        return [self._device_action_row(r) for r in rows]

    def update_device_action(self, action_id: str, status: str, *,
                             approval_id: str | None = None,
                             result: dict | None = None) -> dict[str, Any]:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE gw_device_actions SET status=?, updated_at=?,"
                "approval_id=COALESCE(?,approval_id),"
                "result_json=COALESCE(?,result_json),"
                "completed_at=CASE WHEN ? IN ('COMPLETED','FAILED') THEN ? ELSE completed_at END "
                "WHERE id=?",
                (status, now_iso(), approval_id,
                 json.dumps(result, ensure_ascii=False) if result is not None else None,
                 status, now_iso(), action_id))
        return self.get_device_action(action_id)

    def claim_next_device_action(self, *, max_age_seconds: int = 900) -> dict[str, Any] | None:
        """Ambil atomik satu aksi QUEUED tertua; yang basi kedaluwarsa."""
        cutoff = (datetime.now(timezone.utc) - timedelta(seconds=max_age_seconds)).isoformat()
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE gw_device_actions SET status='EXPIRED', updated_at=? "
                "WHERE status='QUEUED' AND created_at<?", (now_iso(), cutoff))
            r = self._conn.execute(
                "SELECT * FROM gw_device_actions WHERE status='QUEUED' "
                "ORDER BY created_at ASC LIMIT 1").fetchone()
            if r is None:
                return None
            cur = self._conn.execute(
                "UPDATE gw_device_actions SET status='DISPATCHED', claimed_at=?, updated_at=? "
                "WHERE id=? AND status='QUEUED'", (now_iso(), now_iso(), r["id"]))
            if cur.rowcount != 1:
                return None
        return self.get_device_action(r["id"])

    # --- general agent runs ------------------------------------------------
    def create_agent_run(self, goal: str, department: str, plan: list,
                         max_iterations: int) -> dict[str, Any]:
        run_id = str(uuid4())
        ts = now_iso()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO gw_agent_runs(id,goal,department,status,max_iterations,"
                "plan_json,created_at,updated_at) VALUES(?,?,?,'RUNNING',?,?,?,?)",
                (run_id, goal, department, max_iterations,
                 json.dumps(plan, ensure_ascii=False), ts, ts))
        return self.get_agent_run(run_id)

    @staticmethod
    def _agent_run_row(r: sqlite3.Row) -> dict[str, Any]:
        return {"id": r["id"], "goal": r["goal"], "department": r["department"],
                "status": r["status"], "iteration": r["iteration"],
                "max_iterations": r["max_iterations"],
                "plan": json.loads(r["plan_json"]),
                "history": json.loads(r["history_json"]),
                "pending_device_action_id": r["pending_device_action_id"],
                "summary": r["summary"], "created_at": r["created_at"],
                "updated_at": r["updated_at"]}

    def get_agent_run(self, run_id: str) -> dict[str, Any]:
        with self._lock:
            r = self._conn.execute(
                "SELECT * FROM gw_agent_runs WHERE id=?", (run_id,)).fetchone()
        if r is None:
            raise StoreError("Agent run tidak ditemukan.")
        return self._agent_run_row(r)

    def update_agent_run(self, run_id: str, **fields: Any) -> dict[str, Any]:
        allowed = {"status", "iteration", "plan", "history",
                   "pending_device_action_id", "summary"}
        sets, values = [], []
        for key, value in fields.items():
            if key not in allowed:
                raise StoreError(f"Field agent run tidak dikenal: {key}")
            column = {"plan": "plan_json", "history": "history_json"}.get(key, key)
            sets.append(f"{column}=?")
            values.append(json.dumps(value, ensure_ascii=False)
                          if key in ("plan", "history") else value)
        sets.append("updated_at=?")
        values.append(now_iso())
        values.append(run_id)
        with self._lock, self._conn:
            self._conn.execute(
                f"UPDATE gw_agent_runs SET {','.join(sets)} WHERE id=?", values)
        return self.get_agent_run(run_id)

    def close(self) -> None:
        with self._lock:
            self._conn.close()
