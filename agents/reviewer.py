"""Reviewer: memeriksa konsistensi hasil terhadap rencana.

Reviewer bersifat deterministik dan tidak memiliki akses ke approval atau
eksekusi tool. Ia tidak dapat menyetujui tindakan yang membutuhkan Owner.
"""

from agents.models import (
    ExecutionRecord,
    Plan,
    ResearchResult,
    ReviewResult,
)


class Reviewer:
    """Memeriksa kelengkapan dan konsistensi hasil eksekusi."""

    def review(
        self,
        *,
        plan: Plan,
        records: list[ExecutionRecord],
        research: ResearchResult | None,
    ) -> ReviewResult:
        findings: list[str] = []
        evidence: list[dict] = []
        by_step = {record.step_id: record for record in records}

        for step in plan.steps:
            record = by_step.get(step.id)

            if record is None:
                findings.append(f"Langkah {step.id} belum memiliki hasil.")
                continue

            evidence.append(
                {
                    "step_id": step.id,
                    "status": record.status,
                    "tool": record.tool,
                }
            )

            if record.status == "failed":
                findings.append(f"Langkah {step.id} gagal.")
            elif record.status != "completed":
                findings.append(
                    f"Status langkah {step.id} tidak terminal: {record.status}."
                )

        if plan.needs_research:
            if research is None:
                findings.append("Rencana membutuhkan riset tetapi bukti riset tidak ada.")
            elif research.status != "PASS":
                findings.append(
                    f"Riset tidak lengkap: status {research.status}."
                )

        if not records:
            return ReviewResult(
                status="NOT_RUN",
                findings=["Belum ada langkah yang dieksekusi."],
                evidence=evidence,
            )

        if any("gagal" in item for item in findings):
            status = "FAIL"
        elif findings:
            status = "INCONCLUSIVE"
        else:
            status = "PASS"

        return ReviewResult(
            status=status,
            findings=findings,
            evidence=evidence,
        )
