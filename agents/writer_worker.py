"""Worker satu-operasi CREATE-only untuk Writer service."""

from __future__ import annotations

import json
import sys
from typing import Any

from agents.writer import MAX_FILE_SIZE, Writer


PROTOCOL_VERSION = 1
MAX_REQUEST_BYTES = 4 * 1024 * 1024
MAX_RESPONSE_BYTES = 16 * 1024


class _ParentAudit:
    """Audit disimpan parent sebelum/sesudah operasi worker."""

    @staticmethod
    def record(*args: Any, **kwargs: Any) -> None:
        return None


def _respond(value: dict[str, Any]) -> None:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    if len(encoded) > MAX_RESPONSE_BYTES:
        encoded = b'{"status":"error","reason":"response_too_large"}'
    sys.stdout.buffer.write(encoded)
    sys.stdout.buffer.flush()


def _run(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("protocol_version") != PROTOCOL_VERSION:
        return {"status": "error", "reason": "protocol"}

    required = (
        "workspace",
        "target_id",
        "task_id",
        "approval_id",
        "path",
        "content",
    )
    if any(not isinstance(payload.get(key), str) for key in required):
        return {"status": "error", "reason": "request"}

    content = payload["content"]
    if len(content.encode("utf-8")) > MAX_FILE_SIZE:
        return {"status": "error", "reason": "size"}

    try:
        writer = Writer(payload["workspace"], audit=_ParentAudit())
        receipt = writer.create(
            target_id=payload["target_id"],
            task_id=payload["task_id"],
            path=payload["path"],
            content=content,
        )
    except Exception:
        return {"status": "error", "reason": "create"}

    return {
        "status": "created",
        "target_id": receipt.target_id,
        "relative_path": receipt.relative_path,
        "bytes_written": receipt.bytes_written,
        "sha256": receipt.sha256,
    }


def main() -> int:
    raw = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
    if len(raw) > MAX_REQUEST_BYTES:
        _respond({"status": "error", "reason": "request_too_large"})
        return 0

    try:
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("request must be an object")
        result = _run(payload)
    except Exception:
        result = {"status": "error", "reason": "invalid_request"}

    _respond(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
