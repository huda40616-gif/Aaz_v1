"""Parser keputusan AI: tool call atau final answer."""

import json
from dataclasses import dataclass
from typing import Any

from security.json_parser import JSONParserError
from security.policy import PolicyDecision, PolicyEngine


@dataclass(frozen=True, slots=True)
class AgentDecision:
    kind: str
    tool: str | None = None
    arguments: dict[str, Any] | None = None
    content: str | None = None


class DecisionParser:
    """Memvalidasi respons AI tanpa menjalankan tindakan."""

    MAX_INPUT_SIZE = 64 * 1024

    def __init__(self, policy: PolicyEngine | None = None):
        self.policy = policy or PolicyEngine()

    @staticmethod
    def _reject_duplicates(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise JSONParserError("JSON memiliki key duplikat.")
            result[key] = value
        return result

    @staticmethod
    def _reject_constant(value):
        raise JSONParserError("Konstanta JSON tidak valid.")

    def parse(
        self,
        raw: str,
        registered_tools: list[str],
    ) -> AgentDecision:
        if not isinstance(raw, str) or not raw.strip():
            raise JSONParserError("Respons AI kosong.")

        try:
            if len(raw.encode("utf-8")) > self.MAX_INPUT_SIZE:
                raise JSONParserError("Respons AI terlalu besar.")

            data = json.loads(
                raw,
                object_pairs_hook=self._reject_duplicates,
                parse_constant=self._reject_constant,
            )
        except JSONParserError:
            raise
        except (ValueError, RecursionError, UnicodeEncodeError):
            raise JSONParserError("Format JSON tidak valid.") from None

        if not isinstance(data, dict):
            raise JSONParserError("Respons harus berupa objek JSON.")

        if set(data) == {"tool", "arguments"}:
            tool = data["tool"]
            arguments = data["arguments"]

            if not isinstance(tool, str) or not tool:
                raise JSONParserError("Nama tool tidak valid.")

            if not isinstance(arguments, dict):
                raise JSONParserError("Arguments harus berupa objek.")

            result = self.policy.evaluate(
                tool,
                arguments,
                registered_tools,
            )

            if result.decision == PolicyDecision.DENY:
                raise JSONParserError(result.reason)

            return AgentDecision(
                kind="tool",
                tool=tool,
                arguments=arguments,
            )

        if set(data) == {"final"}:
            content = data["final"]

            if not isinstance(content, str) or not content.strip():
                raise JSONParserError("Jawaban akhir kosong atau tidak valid.")

            return AgentDecision(
                kind="final",
                content=content,
            )

        raise JSONParserError(
            "Respons harus berisi tool dan arguments, atau final."
        )
