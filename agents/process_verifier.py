"""Klien Verifier yang menjalankan pemeriksaan pada proses terpisah."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from agents.models import (
    ExecutionRecord,
    Plan,
    VerificationResult,
)
from security.redaction import contains_secret


PROTOCOL_VERSION = 1
MAX_REQUEST_BYTES = 8 * 1024 * 1024
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_PLAN_STEPS = 8
MAX_AUDIT_EVENTS = 20_000
MAX_FINDINGS = 100
MAX_EVIDENCE_ITEMS = 100
MAX_EVIDENCE_ITEM_BYTES = 16 * 1024
DEFAULT_TIMEOUT_SECONDS = 15
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _reject_duplicate_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate verifier response field.")
        result[key] = value
    return result


class ProcessVerifier:
    """Verifier process boundary dengan bukti eksplisit via stdin/stdout.

    Worker tidak dimasukkan ke runtime atau model dan hanya menerima field
    bukti yang dibutuhkan. Batas proses ini bukan sandbox OS: proses anak tetap
    berjalan dengan UID/akses filesystem yang sama.
    """

    os_isolated = False

    def __init__(self, *, timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS) -> None:
        if (
            not isinstance(timeout_seconds, int)
            or isinstance(timeout_seconds, bool)
            or not 1 <= timeout_seconds <= 60
        ):
            raise ValueError("Timeout verifier tidak valid.")
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _inconclusive(reason: str) -> VerificationResult:
        return VerificationResult(
            status="INCONCLUSIVE",
            findings=[reason],
        )

    @staticmethod
    def _payload(
        *,
        task_id: str,
        plan: Plan | None,
        records: list[ExecutionRecord],
        audit_events: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if plan is not None and len(plan.steps) > MAX_PLAN_STEPS:
            raise ValueError("Rencana verifier melebihi batas langkah.")
        if len(records) > MAX_PLAN_STEPS:
            raise ValueError("Record verifier melebihi batas langkah.")
        if len(audit_events) > MAX_AUDIT_EVENTS:
            raise ValueError("Audit verifier melebihi batas jumlah event.")

        minimal_plan = None
        if plan is not None:
            minimal_plan = {
                "steps": [
                    {"id": step.id, "tool": step.tool}
                    for step in plan.steps
                ]
            }

        return {
            "protocol_version": PROTOCOL_VERSION,
            "task_id": task_id,
            "plan": minimal_plan,
            "records": [
                {
                    "step_id": record.step_id,
                    "status": record.status,
                    "tool": record.tool,
                    "subtask_id": record.subtask_id,
                }
                for record in records
            ],
            # Hash-chain verification requires the complete canonical events.
            "audit_events": audit_events,
        }

    def verify(
        self,
        *,
        task_id: str,
        plan: Plan | None,
        records: list[ExecutionRecord],
        audit_events: list[dict[str, Any]],
    ) -> VerificationResult:
        try:
            request = json.dumps(
                self._payload(
                    task_id=task_id,
                    plan=plan,
                    records=records,
                    audit_events=audit_events,
                ),
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            ).encode("utf-8")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError):
            return self._inconclusive("Bukti tidak dapat diserialisasi.")

        if len(request) > MAX_REQUEST_BYTES:
            return self._inconclusive(
                "Bukti melebihi batas ukuran worker verifier."
            )

        # Do not inherit credentials, user configuration, or unrelated
        # environment variables into the verifier process.
        worker_env = {
            "PYTHONPATH": os.fspath(PROJECT_ROOT),
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
        }
        try:
            completed = subprocess.run(
                [sys.executable, "-B", "-m", "agents.verifier_worker"],
                input=request,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                cwd=PROJECT_ROOT,
                env=worker_env,
                timeout=self.timeout_seconds,
                check=False,
                close_fds=True,
                start_new_session=True,
            )
        except subprocess.TimeoutExpired:
            return self._inconclusive("Worker verifier melewati batas waktu.")
        except OSError:
            return self._inconclusive("Worker verifier tidak dapat dijalankan.")

        if completed.returncode != 0:
            return self._inconclusive("Worker verifier gagal.")
        if len(completed.stdout) > MAX_RESPONSE_BYTES:
            return self._inconclusive("Respons worker verifier terlalu besar.")

        try:
            response = json.loads(
                completed.stdout.decode("utf-8"),
                object_pairs_hook=_reject_duplicate_pairs,
                parse_constant=lambda _value: (_ for _ in ()).throw(
                    ValueError("Non-standard verifier response constant.")
                ),
            )
            if not isinstance(response, dict) or set(response) != {
                "status",
                "findings",
                "evidence",
            }:
                raise ValueError("invalid verifier response fields")
            status = response["status"]
            findings = response["findings"]
            evidence = response["evidence"]
            if status not in {"PASS", "FAIL", "INCONCLUSIVE", "NOT_RUN"}:
                raise ValueError("invalid verifier status")
            if (
                not isinstance(findings, list)
                or len(findings) > MAX_FINDINGS
                or not all(isinstance(item, str) for item in findings)
                or any(len(item) > 2000 for item in findings)
                or not isinstance(evidence, list)
                or len(evidence) > MAX_EVIDENCE_ITEMS
                or not all(isinstance(item, dict) for item in evidence)
            ):
                raise ValueError("invalid verifier response")
            if any(contains_secret(item) for item in findings):
                raise ValueError("sensitive verifier finding")
            for item in evidence:
                encoded_item = json.dumps(
                    item,
                    ensure_ascii=False,
                    allow_nan=False,
                    separators=(",", ":"),
                ).encode("utf-8")
                if (
                    len(encoded_item) > MAX_EVIDENCE_ITEM_BYTES
                    or contains_secret(encoded_item.decode("utf-8"))
                ):
                    raise ValueError("oversized verifier evidence")
            if status == "PASS" and not self.os_isolated:
                return VerificationResult(
                    status="INCONCLUSIVE",
                    findings=[
                        *findings,
                        "Worker hanya terpisah secara proses; isolasi OS-level "
                        "belum dibuktikan.",
                    ],
                    evidence=evidence,
                )
            return VerificationResult(
                status=status,
                findings=findings,
                evidence=evidence,
            )
        except (
            UnicodeDecodeError,
            json.JSONDecodeError,
            KeyError,
            TypeError,
            ValueError,
            RecursionError,
        ):
            return self._inconclusive("Respons worker verifier tidak valid.")
