"""Adapter parent untuk Writer service pada proses terpisah."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from runtime.cancellation import CancellationToken
from security.path_guard import PathGuardError, WorkspaceGuard
from security.target_lock import TargetLockError, TargetLockRegistry

from agents.writer import MAX_FILE_SIZE, WriteReceipt, WriterError


PROTOCOL_VERSION = 1
MAX_REQUEST_BYTES = 4 * 1024 * 1024
MAX_RESPONSE_BYTES = 16 * 1024
DEFAULT_TIMEOUT_SECONDS = 30
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ProcessWriter:
    """Jalankan satu operasi Writer via child process, tanpa shell/network.

    Ini service boundary proses, bukan sandbox OS: child tetap memakai UID
    yang sama. Approval, Target ID lock, dan audit intent/completion tetap
    dikendalikan parent AgentRuntime.
    """

    def __init__(
        self,
        workspace: Path | str,
        *,
        audit: Any,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
        locks: TargetLockRegistry | None = None,
    ) -> None:
        try:
            self.guard = WorkspaceGuard(workspace)
        except (PathGuardError, OSError) as exc:
            raise WriterError(str(exc)) from None

        if not callable(getattr(audit, "record", None)):
            raise WriterError("Audit wajib tersedia untuk Writer service.")
        if (
            not isinstance(timeout_seconds, int)
            or isinstance(timeout_seconds, bool)
            or not 1 <= timeout_seconds <= 120
        ):
            raise WriterError("Timeout Writer service tidak valid.")

        self.audit = audit
        self.timeout_seconds = timeout_seconds
        self.locks = locks or TargetLockRegistry()

    def _record(
        self,
        event: str,
        *,
        target_id: str,
        relative_path: str,
        bytes_written: int,
        digest: str,
        task_id: str,
        approval_id: str | None,
        evidence_id: str,
    ) -> None:
        try:
            self.audit.record(
                event,
                task_id=task_id,
                target_id=target_id,
                approval_id=approval_id,
                evidence_id=evidence_id,
                gate_id="NOT_APPLICABLE",
                agent_id="writer_service",
                status="started" if event == "writer_file_create_intent" else "success",
                details={
                    "target_id": target_id,
                    "path": relative_path,
                    "bytes_written": bytes_written,
                    "sha256": digest,
                },
                correlation={
                    "task_id": task_id,
                    "target_id": target_id,
                    "approval_id": approval_id or "NOT_APPLICABLE",
                    "evidence_id": evidence_id,
                    "gate_id": "NOT_APPLICABLE",
                    "agent_id": "writer_service",
                },
            )
        except Exception as exc:
            raise WriterError("Audit Writer service gagal.") from exc

    def create(
        self,
        target_id: str,
        path: str,
        content: str,
        *,
        cancellation: CancellationToken | None = None,
        task_id: str | None = None,
        approval_id: str | None = None,
    ) -> WriteReceipt:
        if (
            not isinstance(target_id, str)
            or not target_id.strip()
            or len(target_id) > 200
        ):
            raise WriterError("Target ID tidak valid.")
        if not isinstance(content, str) or not content.strip():
            raise WriterError("Isi berkas kosong atau tidak valid.")
        if task_id is None or not isinstance(task_id, str) or not task_id:
            raise WriterError("Task ID wajib untuk Writer service.")
        if (
            approval_id is None
            or not isinstance(approval_id, str)
            or not approval_id.strip()
            or len(approval_id) > 200
        ):
            raise WriterError("Approval ID wajib untuk Writer service.")

        encoded_content = content.encode("utf-8")
        if len(encoded_content) > MAX_FILE_SIZE:
            raise WriterError("Isi berkas melebihi batas 2 MB.")
        digest = hashlib.sha256(encoded_content).hexdigest()
        evidence_id = uuid4().hex

        try:
            target = self.guard.resolve(
                path,
                must_exist=False,
                allow_root=False,
            )
            relative_path = str(target.relative_to(self.guard.root))
            lock = self.locks.acquire(target_id.strip(), str(target))
        except (PathGuardError, TargetLockError, ValueError) as exc:
            raise WriterError(str(exc)) from None

        try:
            self.locks.check(target_id.strip(), str(target))
            if cancellation is not None:
                cancellation.check()

            self._record(
                "writer_file_create_intent",
                target_id=target_id.strip(),
                relative_path=relative_path,
                bytes_written=len(encoded_content),
                digest=digest,
                task_id=task_id,
                approval_id=approval_id,
                evidence_id=evidence_id,
            )

            request = json.dumps(
                {
                    "protocol_version": PROTOCOL_VERSION,
                    "workspace": str(self.guard.root),
                    "target_id": target_id.strip(),
                    "task_id": task_id,
                    "approval_id": approval_id,
                    "path": relative_path,
                    "content": content,
                },
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
            if len(request) > MAX_REQUEST_BYTES:
                raise WriterError("Permintaan Writer service terlalu besar.")

            if cancellation is not None:
                cancellation.check()

            try:
                completed = subprocess.run(
                    [sys.executable, "-B", "-m", "agents.writer_worker"],
                    input=request,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    cwd=PROJECT_ROOT,
                    env={
                        "PYTHONPATH": os.fspath(PROJECT_ROOT),
                        "PYTHONIOENCODING": "utf-8",
                        "PYTHONUTF8": "1",
                        "PYTHONDONTWRITEBYTECODE": "1",
                        "PYTHONNOUSERSITE": "1",
                    },
                    timeout=self.timeout_seconds,
                    check=False,
                    close_fds=True,
                )
            except subprocess.TimeoutExpired as exc:
                raise WriterError(
                    "Writer service timeout; status file tidak pasti. "
                    "Periksa target dan audit sebelum mencoba lagi."
                ) from exc
            except OSError as exc:
                raise WriterError(
                    "Writer service tidak dapat dijalankan."
                ) from exc

            if completed.returncode != 0:
                raise WriterError(
                    "Writer service gagal; status file tidak pasti. "
                    "Periksa target sebelum mencoba lagi."
                )
            if len(completed.stdout) > MAX_RESPONSE_BYTES:
                raise WriterError(
                    "Respons Writer service terlalu besar; status tidak pasti."
                )

            try:
                response = json.loads(completed.stdout.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise WriterError(
                    "Respons Writer service tidak valid; status tidak pasti."
                ) from None

            if (
                not isinstance(response, dict)
                or response.get("status") != "created"
                or response.get("target_id") != target_id.strip()
                or response.get("relative_path") != relative_path
                or response.get("bytes_written") != len(encoded_content)
                or response.get("sha256") != digest
            ):
                raise WriterError(
                    "Writer service menolak atau memberi receipt tidak cocok. "
                    "Periksa target dan audit sebelum mencoba lagi."
                )

            try:
                self._record(
                    "writer_file_created",
                    target_id=target_id.strip(),
                    relative_path=relative_path,
                    bytes_written=len(encoded_content),
                    digest=digest,
                    task_id=task_id,
                    approval_id=approval_id,
                    evidence_id=evidence_id,
                )
            except WriterError:
                raise WriterError(
                    "File sudah dibuat, tetapi audit completion gagal. "
                    "Jangan ulangi dengan target berbeda; periksa audit."
                ) from None

            return WriteReceipt(
                target_id=target_id.strip(),
                path=str(target),
                relative_path=relative_path,
                bytes_written=len(encoded_content),
                sha256=digest,
                created_at=datetime.now(timezone.utc).isoformat(),
            )
        finally:
            try:
                self.locks.release(
                    lock,
                    target_id=target_id.strip(),
                    path=str(target),
                )
            except TargetLockError:
                pass
