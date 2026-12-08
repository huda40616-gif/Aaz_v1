"""Kontrak pesan antaragen dengan validasi ketat dan batas ukuran."""

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from agents.models import COMPONENT_NAMES, LEGACY_ROLE_ALIASES, ROLE_NAMES
from security.redaction import contains_secret


MAX_MESSAGE_BYTES = 64 * 1024
MAX_OUTPUT_BYTES = 16 * 1024
_ROLES = set(ROLE_NAMES) | set(COMPONENT_NAMES) | set(LEGACY_ROLE_ALIASES)
_STATUSES = {
    "pending", "running", "completed", "failed", "cancelled",
    "waiting_approval", "blocked", "inconclusive", "not_run",
}
_FIELDS = {
    "task_id", "agent_id", "role", "input", "output", "status",
    "created_at", "updated_at", "error", "evidence", "parent_task_id",
}


class MessageContractError(ValueError):
    """Pesan agen tidak sesuai kontrak."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _reject_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise MessageContractError("Pesan memiliki key JSON duplikat.")
        result[key] = value
    return result


def _validate_payload(value: Any, *, is_output: bool = False) -> None:
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, RecursionError, UnicodeEncodeError):
        raise MessageContractError("Payload pesan bukan JSON valid.") from None
    limit = MAX_OUTPUT_BYTES if is_output else MAX_MESSAGE_BYTES
    if len(encoded) > limit:
        raise MessageContractError("Payload pesan melebihi batas ukuran.")

    def walk(item: Any, depth: int = 0) -> None:
        if depth > 12:
            raise MessageContractError("Payload pesan terlalu dalam.")
        if isinstance(item, str) and contains_secret(item):
            raise MessageContractError("Pesan memuat pola kredensial terlarang.")
        if isinstance(item, dict):
            if len(item) > 100:
                raise MessageContractError("Objek pesan terlalu besar.")
            for key, child in item.items():
                if not isinstance(key, str) or len(key) > 200:
                    raise MessageContractError("Nama field payload tidak valid.")
                walk(child, depth + 1)
        elif isinstance(item, list):
            if len(item) > 100:
                raise MessageContractError("Daftar payload terlalu besar.")
            for child in item:
                walk(child, depth + 1)
        elif item is not None and not isinstance(item, (str, bool, int, float)):
            raise MessageContractError("Tipe payload tidak didukung.")

    walk(value)


@dataclass(frozen=True, slots=True)
class AgentMessage:
    task_id: str
    agent_id: str
    role: str
    input: dict[str, Any]
    output: dict[str, Any]
    status: str
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)
    error: str | None = None
    evidence: list[dict[str, Any]] = field(default_factory=list)
    parent_task_id: str | None = None

    def __post_init__(self) -> None:
        for name, value, limit in (
            ("task_id", self.task_id, 128),
            ("agent_id", self.agent_id, 128),
        ):
            if not isinstance(value, str) or not value or len(value) > limit:
                raise MessageContractError(f"{name} tidak valid.")
        if self.role not in _ROLES:
            raise MessageContractError("Role tidak dikenal.")
        if self.status not in _STATUSES:
            raise MessageContractError("Status pesan tidak dikenal.")
        if not isinstance(self.input, dict) or not isinstance(self.output, dict):
            raise MessageContractError("Input dan output wajib berupa object.")
        if not isinstance(self.evidence, list) or not all(isinstance(x, dict) for x in self.evidence):
            raise MessageContractError("Evidence wajib berupa daftar object.")
        if self.error is not None and (not isinstance(self.error, str) or len(self.error) > 1000):
            raise MessageContractError("Error tidak valid.")
        if self.parent_task_id is not None and (
            not isinstance(self.parent_task_id, str) or len(self.parent_task_id) > 128
        ):
            raise MessageContractError("parent_task_id tidak valid.")
        for stamp in (self.created_at, self.updated_at):
            try:
                datetime.fromisoformat(stamp)
            except (TypeError, ValueError):
                raise MessageContractError("Timestamp pesan tidak valid.") from None
        _validate_payload(self.input)
        _validate_payload(self.output, is_output=True)
        _validate_payload(self.evidence)
        if self.error and contains_secret(self.error):
            raise MessageContractError("Error memuat pola kredensial terlarang.")
        if len(self.to_json().encode("utf-8")) > MAX_MESSAGE_BYTES:
            raise MessageContractError("Pesan melebihi batas 64 KiB.")

    @classmethod
    def create(
        cls,
        *,
        task_id: str,
        role: str,
        input: dict[str, Any],
        output: dict[str, Any] | None = None,
        status: str = "completed",
        evidence: list[dict[str, Any]] | None = None,
        parent_task_id: str | None = None,
        error: str | None = None,
    ) -> "AgentMessage":
        return cls(
            task_id=task_id,
            agent_id=f"{role}:{uuid4()}",
            role=role,
            input=input,
            output=output or {},
            status=status,
            evidence=evidence or [],
            parent_task_id=parent_task_id,
            error=error,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "agent_id": self.agent_id,
            "role": self.role,
            "input": self.input,
            "output": self.output,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "error": self.error,
            "evidence": self.evidence,
            "parent_task_id": self.parent_task_id,
        }

    def to_json(self) -> str:
        return json.dumps(
            self.to_dict(),
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )

    @classmethod
    def from_json(cls, raw: str) -> "AgentMessage":
        if not isinstance(raw, str):
            raise MessageContractError("Pesan harus berupa teks JSON.")
        try:
            if len(raw.encode("utf-8")) > MAX_MESSAGE_BYTES:
                raise MessageContractError("Pesan melebihi batas 64 KiB.")
            data = json.loads(
                raw,
                object_pairs_hook=_reject_duplicates,
                parse_constant=lambda _: (_ for _ in ()).throw(
                    MessageContractError("Konstanta JSON nonstandar ditolak.")
                ),
            )
        except MessageContractError:
            raise
        except (ValueError, UnicodeEncodeError, RecursionError):
            raise MessageContractError("Format pesan JSON tidak valid.") from None
        if not isinstance(data, dict) or set(data) != _FIELDS:
            raise MessageContractError("Field pesan tidak sesuai kontrak ketat.")
        try:
            return cls(**data)
        except TypeError:
            raise MessageContractError("Field pesan tidak sesuai tipe.") from None
