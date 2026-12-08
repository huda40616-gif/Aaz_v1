"""Worker proses terpisah untuk verifikasi bukti JSON yang read-only."""

from __future__ import annotations

import json
import sys
from typing import Any

from agents.models import ExecutionRecord, Plan, PlanStep, VerificationResult
from agents.verifier import Verifier
from security.redaction import contains_secret


MAX_REQUEST_BYTES = 8 * 1024 * 1024
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_PLAN_STEPS = 8
MAX_RECORDS = 8
MAX_AUDIT_EVENTS = 20_000
MAX_FINDINGS = 100
MAX_EVIDENCE_ITEMS = 100
MAX_EVIDENCE_ITEM_BYTES = 16 * 1024
PROTOCOL_VERSION = 1
REQUEST_FIELDS = {
    "protocol_version",
    "task_id",
    "plan",
    "records",
    "audit_events",
}


def _inconclusive(message: str) -> VerificationResult:
    return VerificationResult(status="INCONCLUSIVE", findings=[message])


def _reject_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field.")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("Non-standard JSON constant.")


def _verify(payload: dict[str, Any]) -> VerificationResult:
    if set(payload) != REQUEST_FIELDS:
        return _inconclusive("Field permintaan verifier tidak sesuai.")

    if payload.get("protocol_version") != PROTOCOL_VERSION:
        return _inconclusive("Versi protokol verifier tidak didukung.")

    task_id = payload.get("task_id")
    if not isinstance(task_id, str) or not task_id or len(task_id) > 200:
        return _inconclusive("Task ID tidak valid.")

    raw_plan = payload.get("plan")
    plan = None
    if raw_plan is not None:
        if not isinstance(raw_plan, dict) or set(raw_plan) != {"steps"}:
            return _inconclusive("Rencana bukti tidak valid.")
        raw_steps = raw_plan.get("steps")
        if (
            not isinstance(raw_steps, list)
            or len(raw_steps) > MAX_PLAN_STEPS
        ):
            return _inconclusive("Daftar langkah bukti tidak valid.")
        try:
            if not all(
                isinstance(step, dict)
                and set(step) == {"id", "tool"}
                and isinstance(step.get("id"), str)
                and (
                    step.get("tool") is None
                    or isinstance(step.get("tool"), str)
                )
                for step in raw_steps
            ):
                return _inconclusive("Field langkah bukti tidak valid.")
            plan = Plan(
                goal="",
                steps=tuple(
                    PlanStep(
                        id=step["id"],
                        description="",
                        tool=step.get("tool"),
                    )
                    for step in raw_steps
                ),
            )
        except (KeyError, TypeError, ValueError):
            return _inconclusive("Langkah rencana bukti tidak valid.")

    raw_records = payload.get("records")
    raw_events = payload.get("audit_events")
    if (
        not isinstance(raw_records, list)
        or len(raw_records) > MAX_RECORDS
        or not isinstance(raw_events, list)
        or len(raw_events) > MAX_AUDIT_EVENTS
    ):
        return _inconclusive("Bukti eksekusi atau audit tidak valid.")

    try:
        required_record_fields = {"step_id", "status", "tool", "subtask_id"}
        if not all(
            isinstance(item, dict)
            and set(item) == required_record_fields
            and isinstance(item.get("step_id"), str)
            and isinstance(item.get("status"), str)
            and (item.get("tool") is None or isinstance(item.get("tool"), str))
            and (
                item.get("subtask_id") is None
                or isinstance(item.get("subtask_id"), str)
            )
            for item in raw_records
        ):
            return _inconclusive("Field catatan eksekusi tidak valid.")
        records = [
            ExecutionRecord(
                step_id=item["step_id"],
                status=item["status"],
                tool=item.get("tool"),
                subtask_id=item.get("subtask_id"),
            )
            for item in raw_records
        ]
    except (KeyError, TypeError, ValueError):
        return _inconclusive("Catatan eksekusi tidak valid.")

    if not all(isinstance(event, dict) for event in raw_events):
        return _inconclusive("Entri audit tidak valid.")

    return Verifier().verify(
        task_id=task_id,
        plan=plan,
        records=records,
        audit_events=raw_events,
    )


def main() -> int:
    raw = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
    if len(raw) > MAX_REQUEST_BYTES:
        result = _inconclusive("Permintaan verifikasi melebihi batas ukuran.")
    else:
        try:
            payload = json.loads(
                raw.decode("utf-8"),
                object_pairs_hook=_reject_duplicates,
                parse_constant=_reject_constant,
            )
            if not isinstance(payload, dict):
                raise ValueError("payload must be an object")
            result = _verify(payload)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            result = _inconclusive("Permintaan verifikasi tidak valid.")
        except Exception:
            result = _inconclusive("Worker verifier gagal secara aman.")

    response_value = result.to_dict()
    try:
        if (
            set(response_value) != {"status", "findings", "evidence"}
            or response_value.get("status")
            not in {"PASS", "FAIL", "INCONCLUSIVE", "NOT_RUN"}
            or not isinstance(response_value.get("findings"), list)
            or len(response_value["findings"]) > MAX_FINDINGS
            or not all(
                isinstance(item, str)
                and len(item) <= 2000
                and not contains_secret(item)
                for item in response_value["findings"]
            )
            or not isinstance(response_value.get("evidence"), list)
            or len(response_value["evidence"]) > MAX_EVIDENCE_ITEMS
            or not all(isinstance(item, dict) for item in response_value["evidence"])
        ):
            raise ValueError("invalid verifier response")
        for item in response_value["evidence"]:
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
                raise ValueError("invalid verifier evidence")

        response = json.dumps(
            response_value,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError):
        response = json.dumps(
            _inconclusive(
                "Hasil verifier tidak memenuhi batas protokol."
            ).to_dict(),
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    if len(response) > MAX_RESPONSE_BYTES:
        response = json.dumps(
            _inconclusive("Hasil verifikasi melebihi batas ukuran.").to_dict(),
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    sys.stdout.buffer.write(response)
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
