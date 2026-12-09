"""Redaksi audit dan keluaran untuk mencegah kebocoran kredensial."""

import math
import re
from collections import Counter
from typing import Any


_SECRET_PATTERNS = (
    re.compile(
        r"(?i)\b(?:sk-[A-Za-z0-9_-]{16,}|hf_[A-Za-z0-9]{16,}|"
        r"gh[pousr]_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}|"
        r"AIza[0-9A-Za-z_-]{20,}|AKIA[0-9A-Z]{16})\b"
    ),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{12,}"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    re.compile(
        r"(?i)\b(?:api[_-]?key|access[_-]?token|auth[_-]?token|"
        r"refresh[_-]?token|client[_-]?secret|password|passwd|secret)"
        r"\s*[:=]\s*[\"']?[^\s\"',;]{4,}"
    ),
    re.compile(
        r"(?im)^\s*[A-Za-z0-9_.-]*"
        r"(?:TOKEN|SECRET|PASSWORD|PASSWD|API_KEY|APIKEY|PRIVATE_KEY)"
        r"\s*=\s*\S{4,}\s*$"
    ),
)

_SENSITIVE_KEYS = re.compile(
    r"(?i)(?:api.?key|token|password|passwd|secret|credential|"
    r"private.?key|prompt|response|content|authorization)"
)

# Token panjang dengan campuran huruf/angka dan entropi tinggi.
_HIGH_ENTROPY_CANDIDATE = re.compile(r"[A-Za-z0-9_+/=.-]{24,}")


def contains_secret(value: str) -> bool:
    if not isinstance(value, str):
        return False
    return any(pattern.search(value) for pattern in _SECRET_PATTERNS)


def _entropy(token: str) -> float:
    counts = Counter(token)
    length = len(token)
    return -sum(
        (count / length) * math.log2(count / length)
        for count in counts.values()
    )


def looks_high_entropy(token: str) -> bool:
    """Deteksi token acak panjang tanpa mengandalkan pola nama kunci."""
    if len(token) < 32:
        return False
    classes = sum(
        bool(re.search(pattern, token))
        for pattern in (r"[a-z]", r"[A-Z]", r"[0-9]", r"[^A-Za-z0-9]")
    )
    return classes >= 3 and _entropy(token) >= 4.2


def redact_text(value: str, *, max_string: int = 1000) -> str:
    """Redaksi teks bebas sebelum ditulis ke log atau dikembalikan."""
    if not isinstance(value, str):
        return "[REDACTED]"

    text = value
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)

    def replace_entropy(match: re.Match) -> str:
        token = match.group(0)
        return "[REDACTED]" if looks_high_entropy(token) else token

    text = _HIGH_ENTROPY_CANDIDATE.sub(replace_entropy, text)

    if len(text) > max_string:
        return text[:max_string] + "[TRUNCATED]"

    return text


def redact_value(value: Any, *, key: str = "", max_string: int = 1000) -> Any:
    """Redaksi key sensitif, pola kredensial, struktur besar, dan teks panjang."""
    if _SENSITIVE_KEYS.search(key):
        return "[REDACTED]"
    if isinstance(value, str):
        return redact_text(value, max_string=max_string)
    if isinstance(value, dict):
        return {
            str(child_key)[:100]: redact_value(
                child_value,
                key=str(child_key),
                max_string=max_string,
            )
            for child_key, child_value in list(value.items())[:50]
        }
    if isinstance(value, (list, tuple)):
        return [
            redact_value(item, max_string=max_string)
            for item in list(value)[:50]
        ]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return f"[UNSUPPORTED:{type(value).__name__}]"
