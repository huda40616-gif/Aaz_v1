"""Parser JSON ketat untuk rencana tindakan AI."""

import json
from dataclasses import dataclass
from typing import Any

from security.policy import PolicyEngine, PolicyDecision


class JSONParserError(ValueError):
    """Kesalahan validasi keluaran JSON AI."""


@dataclass(frozen=True, slots=True)
class ParsedAction:
    tool: str
    arguments: dict[str, Any]


class ActionJSONParser:
    """Memvalidasi JSON tindakan tanpa menjalankan tool."""

    MAX_INPUT_SIZE = 64 * 1024

    def __init__(self, policy: PolicyEngine | None = None):
        self.policy = policy or PolicyEngine()

    @staticmethod
    def _reject_duplicates(pairs):
        result = {}

        for key, value in pairs:
            if key in result:
                raise JSONParserError(
                    f"Kunci JSON duplikat: {key}"
                )
            result[key] = value

        return result

    @staticmethod
    def _reject_constant(value):
        raise JSONParserError(
            f"Nilai JSON nonstandar ditolak: {value}"
        )

    def parse(
        self,
        raw: str,
        registered_tools: list[str],
    ) -> ParsedAction:

        if not isinstance(raw, str):
            raise JSONParserError("Input harus berupa teks.")

        if not raw.strip():
            raise JSONParserError("Input JSON kosong.")

        try:
            size = len(raw.encode("utf-8"))
        except UnicodeEncodeError:
            raise JSONParserError("Encoding teks tidak valid.") from None

        if size > self.MAX_INPUT_SIZE:
            raise JSONParserError("Ukuran JSON melebihi batas.")

        try:
            data = json.loads(
                raw,
                object_pairs_hook=self._reject_duplicates,
                parse_constant=self._reject_constant,
            )
        except JSONParserError:
            raise
        except (json.JSONDecodeError, ValueError, RecursionError):
            raise JSONParserError("Format JSON tidak valid.") from None

        if not isinstance(data, dict):
            raise JSONParserError(
                "Objek utama harus berupa JSON object."
            )

        if set(data) != {"tool", "arguments"}:
            raise JSONParserError(
                "JSON wajib berisi tepat: tool dan arguments."
            )

        tool = data["tool"]
        arguments = data["arguments"]

        if not isinstance(tool, str) or not tool:
            raise JSONParserError("Nama tool tidak valid.")

        if not isinstance(arguments, dict):
            raise JSONParserError(
                "Arguments harus berupa JSON object."
            )

        result = self.policy.evaluate(
            tool,
            arguments,
            registered_tools,
        )

        if result.decision == PolicyDecision.DENY:
            raise JSONParserError(
                f"Tindakan tidak memenuhi kebijakan: {result.reason}"
            )

        return ParsedAction(
            tool=tool,
            arguments=arguments,
        )
