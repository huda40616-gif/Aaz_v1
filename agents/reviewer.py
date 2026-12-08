"""Reviewer: memeriksa konsistensi hasil terhadap rencana.

Reviewer bersifat deterministik dan tidak memiliki akses ke approval atau
eksekusi tool. Ia tidak dapat menyetujui tindakan yang membutuhkan Owner.
"""

from agents.models import (
    BuildProposal,
    ExecutionRecord,
    Plan,
    ResearchResult,
    ReviewResult,
)


class Reviewer:
    """Memeriksa kelengkapan dan konsistensi hasil eksekusi."""

    def review_proposal(self, proposal: BuildProposal) -> ReviewResult:
        """Check proposal metadata before Runtime can request approval."""
        findings: list[str] = []
        if not isinstance(proposal, BuildProposal):
            return ReviewResult(
                status="INCONCLUSIVE",
                findings=["Proposal tidak memiliki tipe yang diharapkan."],
            )
        if (
            not proposal.proposal_id
            or not proposal.task_id
            or not proposal.step_id
            or len(proposal.proposal_id) > 200
            or len(proposal.task_id) > 200
            or len(proposal.step_id) > 128
        ):
            findings.append("Identitas proposal tidak valid.")
        if proposal.operation != "CREATE":
            findings.append("Operasi proposal bukan CREATE.")
        if (
            not proposal.path
            or proposal.path == "."
            or proposal.path.startswith("/")
            or ".." in proposal.path.split("/")
            or any(
                part.lower().startswith(".env")
                for part in proposal.path.split("/")
            )
        ):
            findings.append("Path proposal tidak memenuhi batas relatif.")
        if proposal.content_bytes <= 0 or proposal.content_bytes > 2 * 1024 * 1024:
            findings.append("Ukuran konten proposal tidak valid.")
        if len(proposal.content_sha256) != 64 or any(
            char not in "0123456789abcdef"
            for char in proposal.content_sha256
        ):
            findings.append("Digest proposal tidak valid.")
        return ReviewResult(
            status="FAIL" if findings else "PASS",
            findings=findings,
            evidence=[
                {
                    "proposal_id": proposal.proposal_id,
                    "step_id": proposal.step_id,
                    "operation": proposal.operation,
                    "path": proposal.path,
                    "content_bytes": proposal.content_bytes,
                    "content_sha256": proposal.content_sha256,
                }
            ],
        )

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
