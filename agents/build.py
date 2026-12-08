"""Proposal-only Build/Implementer stage.

The Build stage converts an approved plan step into metadata describing a
CREATE-only operation. It never writes files or invokes Runtime, Executor, or
Writer. Runtime remains responsible for authorization and execution.
"""

from __future__ import annotations

import hashlib
from pathlib import PurePosixPath
from uuid import uuid4

from agents.models import BuildProposal, PlanStep
from security.redaction import contains_secret


MAX_PROPOSAL_BYTES = 2 * 1024 * 1024


class BuildProposalError(ValueError):
    """A proposed change is outside the Build/Implementer contract."""


class BuildImplementer:
    """Create metadata-only proposals for CREATE operations."""

    def propose(self, *, task_id: str, step: PlanStep) -> BuildProposal:
        if not isinstance(task_id, str) or not task_id or len(task_id) > 200:
            raise BuildProposalError("Task ID proposal tidak valid.")
        if not isinstance(step, PlanStep) or step.tool != "write_file":
            raise BuildProposalError(
                "Build hanya menerima langkah write_file CREATE-only."
            )
        if not isinstance(step.arguments, dict) or set(step.arguments) != {
            "path",
            "content",
        }:
            raise BuildProposalError("Argumen proposal CREATE tidak valid.")

        path = step.arguments["path"]
        content = step.arguments["content"]
        if (
            not isinstance(path, str)
            or not path.strip()
            or len(path) > 4096
            or "\x00" in path
        ):
            raise BuildProposalError("Path proposal tidak valid.")
        normalized = PurePosixPath(path)
        if (
            normalized.is_absolute()
            or normalized == PurePosixPath(".")
            or ".." in normalized.parts
        ):
            raise BuildProposalError("Path proposal harus relatif dan terbatas.")
        if any(
            part.lower().startswith(".env")
            or any(
                token in part.lower()
                for token in ("secret", "credential", "private_key")
            )
            for part in normalized.parts
        ):
            raise BuildProposalError("Path proposal termasuk lokasi sensitif.")
        if not isinstance(content, str) or not content.strip():
            raise BuildProposalError("Konten CREATE tidak boleh kosong.")
        if contains_secret(content):
            raise BuildProposalError("Konten proposal memuat pola kredensial.")

        try:
            payload = content.encode("utf-8")
        except UnicodeEncodeError:
            raise BuildProposalError("Konten proposal bukan UTF-8 valid.") from None
        if len(payload) > MAX_PROPOSAL_BYTES:
            raise BuildProposalError("Konten proposal melewati batas 2 MiB.")

        return BuildProposal(
            proposal_id=uuid4().hex,
            task_id=task_id,
            step_id=step.id,
            operation="CREATE",
            path=normalized.as_posix(),
            content_bytes=len(payload),
            content_sha256=hashlib.sha256(payload).hexdigest(),
        )
