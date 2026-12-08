"""Policy Engine untuk mengendalikan izin penggunaan tool."""

from dataclasses import dataclass
from enum import Enum
from typing import Any


class PolicyDecision(str, Enum):
    ALLOW = "allow"
    REQUIRE_APPROVAL = "require_approval"
    DENY = "deny"


@dataclass(frozen=True, slots=True)
class PolicyResult:
    decision: PolicyDecision
    reason: str


class PolicyEngine:
    """Memvalidasi tool dan argumen sebelum eksekusi."""

    MAX_TEXT_SIZE = 2 * 1024 * 1024
    MAX_PATH_LENGTH = 4096
    DENIED_TOOLS = frozenset({"edit_file", "create_directory"})

    SCHEMAS = {
        "read_file": {
            "required": {"path": str},
            "optional": {},
            "decision": PolicyDecision.ALLOW,
        },
        "list_directory": {
            "required": {},
            "optional": {"path": str},
            "decision": PolicyDecision.ALLOW,
        },
        "write_file": {
            "required": {"path": str, "content": str},
            "optional": {},
            "decision": PolicyDecision.REQUIRE_APPROVAL,
        },
        "edit_file": {
            "required": {
                "path": str,
                "old_text": str,
                "new_text": str,
            },
            "optional": {"replace_all": bool},
            "decision": PolicyDecision.REQUIRE_APPROVAL,
        },
        "create_directory": {
            "required": {"path": str},
            "optional": {},
            "decision": PolicyDecision.REQUIRE_APPROVAL,
        },
    }

    def evaluate(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        registered_tools: list[str],
    ) -> PolicyResult:
        """Memutuskan apakah sebuah tool boleh dijalankan."""

        if not isinstance(tool_name, str) or not tool_name:
            return PolicyResult(
                PolicyDecision.DENY,
                "Nama tool tidak valid.",
            )

        if tool_name not in registered_tools:
            return PolicyResult(
                PolicyDecision.DENY,
                "Tool tidak terdaftar.",
            )

        if tool_name in self.DENIED_TOOLS:
            return PolicyResult(
                PolicyDecision.DENY,
                "Operasi mutasi ini tidak diizinkan; gunakan Writer CREATE-only.",
            )

        schema = self.SCHEMAS.get(tool_name)

        if schema is None:
            return PolicyResult(
                PolicyDecision.DENY,
                "Tool belum memiliki aturan keamanan.",
            )

        if not isinstance(arguments, dict):
            return PolicyResult(
                PolicyDecision.DENY,
                "Argumen harus berupa dictionary.",
            )

        required = schema["required"]
        optional = schema["optional"]

        if not set(required).issubset(arguments):
            return PolicyResult(
                PolicyDecision.DENY,
                "Argumen wajib tidak lengkap.",
            )

        allowed_keys = set(required) | set(optional)

        if not set(arguments).issubset(allowed_keys):
            return PolicyResult(
                PolicyDecision.DENY,
                "Terdapat argumen yang tidak diizinkan.",
            )

        for name, expected_type in {**required, **optional}.items():
            if name not in arguments:
                continue

            value = arguments[name]

            if not isinstance(value, expected_type):
                return PolicyResult(
                    PolicyDecision.DENY,
                    f"Tipe argumen {name} tidak valid.",
                )

            if name == "path":
                if (
                    not value
                    or len(value) > self.MAX_PATH_LENGTH
                    or "\x00" in value
                ):
                    return PolicyResult(
                        PolicyDecision.DENY,
                        "Path tidak valid.",
                    )

            if name in {"content", "old_text", "new_text"}:
                if len(value.encode("utf-8")) > self.MAX_TEXT_SIZE:
                    return PolicyResult(
                        PolicyDecision.DENY,
                        f"Ukuran argumen {name} melebihi batas.",
                    )

            if name == "old_text" and not value:
                return PolicyResult(
                    PolicyDecision.DENY,
                    "Teks lama tidak boleh kosong.",
                )

        if tool_name == "write_file" and not arguments["content"].strip():
            return PolicyResult(
                PolicyDecision.DENY,
                "Konten file tidak boleh kosong.",
            )

        return PolicyResult(
            schema["decision"],
            "Tool dan argumen memenuhi kebijakan.",
        )
