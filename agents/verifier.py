"""Verifier independen dan read-only.

Verifier tidak menerima AgentRuntime, ToolRegistry, atau ApprovalManager.
Ia hanya menerima data bukti yang sudah tercatat dan memeriksa konsistensinya.
"""

from typing import Any

from agents.models import (
    ExecutionRecord,
    Plan,
    VerificationResult,
)
from security.audit import verify_event_chain


class Verifier:
    """Memvalidasi bukti aktual; tidak menjalankan atau mengubah apa pun."""

    def verify(
        self,
        *,
        task_id: str,
        plan: Plan | None,
        records: list[ExecutionRecord],
        audit_events: list[dict[str, Any]],
    ) -> VerificationResult:
        if not isinstance(task_id, str) or not task_id or len(task_id) > 200:
            return VerificationResult(
                status="INCONCLUSIVE",
                findings=["Task ID bukti tidak valid."],
            )

        if not isinstance(records, list) or not all(
            isinstance(record, ExecutionRecord) for record in records
        ):
            return VerificationResult(
                status="INCONCLUSIVE",
                findings=["Format catatan eksekusi tidak valid."],
            )

        if not isinstance(audit_events, list) or not all(
            isinstance(event, dict) for event in audit_events
        ):
            return VerificationResult(
                status="INCONCLUSIVE",
                findings=["Format event audit tidak valid."],
            )

        if plan is None:
            return VerificationResult(
                status="NOT_RUN",
                findings=["Rencana tidak tersedia untuk diverifikasi."],
            )

        if not records:
            return VerificationResult(
                status="NOT_RUN",
                findings=["Tidak ada hasil eksekusi yang dapat diverifikasi."],
            )

        findings: list[str] = []
        evidence: list[dict[str, Any]] = []

        chain_invalid = False
        chain_unanchored = False
        if audit_events:
            has_hashes = all(
                isinstance(event, dict)
                and isinstance(event.get("hash"), str)
                for event in audit_events
            )
            chain = (
                verify_event_chain(audit_events)
                if has_hashes
                else {"ok": False}
            )
            if not chain["ok"]:
                chain_invalid = True
                findings.append(
                    "Rantai hash audit hilang atau tidak valid; bukti tidak "
                    "dapat dipercaya."
                )
            elif chain.get("external_anchor_status") != "TRUSTED":
                chain_unanchored = True
                findings.append(
                    "Rantai lokal konsisten, tetapi anchor eksternal tepercaya "
                    "belum diverifikasi; kelengkapan historis tidak dapat "
                    "dipastikan."
                )

        task_events = [
            event for event in audit_events if event.get("task_id") == task_id
        ]

        has_task_start = any(
            event.get("event") == "orchestrator_task_started"
            for event in task_events
        )
        if not has_task_start:
            findings.append("Audit task_started untuk task induk tidak ditemukan.")

        by_step = {record.step_id: record for record in records}
        audit_tool_events = {
            event.get("task_id")
            for event in audit_events
            if event.get("event") == "tool_execution_completed"
        }

        for step in plan.steps:
            record = by_step.get(step.id)
            if record is None:
                findings.append(f"Langkah {step.id} tidak memiliki bukti hasil.")
                continue

            if record.status == "failed":
                findings.append(f"Langkah {step.id} gagal.")
                continue

            if record.status != "completed":
                findings.append(
                    f"Langkah {step.id} belum selesai ({record.status})."
                )
                continue

            if step.tool is None:
                evidence.append(
                    {
                        "step_id": step.id,
                        "kind": "analysis",
                        "status": "completed",
                    }
                )
                continue

            if not record.subtask_id:
                findings.append(
                    f"Langkah {step.id} tidak memiliki subtask bukti."
                )
                continue

            if record.subtask_id not in audit_tool_events:
                findings.append(
                    f"Audit tool_execution_completed untuk langkah {step.id} "
                    "tidak ditemukan."
                )
                continue

            evidence.append(
                {
                    "step_id": step.id,
                    "kind": "tool",
                    "subtask_id": record.subtask_id,
                    "audit_event": "tool_execution_completed",
                }
            )

        if chain_invalid or chain_unanchored:
            status = "INCONCLUSIVE"
        elif not has_task_start or any(
            "tidak ditemukan" in finding or "tidak memiliki" in finding
            for finding in findings
        ):
            status = "INCONCLUSIVE"
        elif findings:
            status = "FAIL"
        else:
            status = "PASS"

        return VerificationResult(
            status=status,
            findings=findings,
            evidence=evidence,
        )
