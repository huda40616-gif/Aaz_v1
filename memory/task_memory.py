"""Working memory per-task dan persistent memory metadata berbasis SQLite."""

import json
import sqlite3
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from security.redaction import contains_secret


MAX_VALUE_BYTES = 8 * 1024
MAX_TASK_KEYS = 64
MAX_PERSISTED_ROWS = 1000


class MemoryError(ValueError):
    """Nilai memory melanggar kontrak atau batas penyimpanan."""


class TaskMemory:
    """Memory berpartisi per task; persistent store hanya menyimpan nilai tervalidasi."""

    def __init__(self, database: Path | str | None = None) -> None:
        self.database = (
            Path(database)
            if database is not None
            else Path(__file__).resolve().parent.parent
            / "data"
            / "agentic_ai_zero_f9.sqlite3"
        )
        self._working: dict[str, OrderedDict[str, Any]] = {}

    @staticmethod
    def _validate(task_id: str, key: str, value: Any) -> str:
        if not isinstance(task_id, str) or not task_id or len(task_id) > 128:
            raise MemoryError("Task ID memory tidak valid.")
        if not isinstance(key, str) or not key or len(key) > 100:
            raise MemoryError("Key memory tidak valid.")
        if any(
            word in key.lower()
            for word in (
                "secret",
                "token",
                "password",
                "passwd",
                "prompt",
                "content",
                "credential",
                "api_key",
                "apikey",
                "private_key",
            )
        ):
            raise MemoryError("Key memory berpotensi menyimpan data sensitif.")
        try:
            encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        except (TypeError, ValueError, RecursionError, UnicodeEncodeError):
            raise MemoryError("Nilai memory harus JSON valid.") from None
        if len(encoded.encode("utf-8")) > MAX_VALUE_BYTES:
            raise MemoryError("Nilai memory melebihi batas 8 KiB.")

        def scan(item: Any) -> None:
            if isinstance(item, str) and contains_secret(item):
                raise MemoryError("Nilai memory memuat pola kredensial.")
            if isinstance(item, dict):
                for child in item.values():
                    scan(child)
            elif isinstance(item, list):
                for child in item:
                    scan(child)
        scan(value)
        return encoded

    def remember(
        self,
        task_id: str,
        key: str,
        value: Any,
        *,
        persistent: bool = False,
    ) -> None:
        encoded = self._validate(task_id, key, value)
        bucket = self._working.setdefault(task_id, OrderedDict())
        bucket[key] = json.loads(encoded)
        bucket.move_to_end(key)
        while len(bucket) > MAX_TASK_KEYS:
            bucket.popitem(last=False)
        if persistent:
            self._persist(task_id, key, encoded)

    def recall(self, task_id: str, key: str, *, persistent: bool = False) -> Any:
        bucket = self._working.get(task_id, {})
        if key in bucket:
            return bucket[key]
        if not persistent or not self.database.exists():
            return None
        with sqlite3.connect(self.database, timeout=2.0) as connection:
            row = connection.execute(
                "SELECT value_json FROM task_memory WHERE task_id = ? AND memory_key = ?",
                (task_id, key),
            ).fetchone()
        if row is None:
            return None
        value = json.loads(row[0])
        self._validate(task_id, key, value)
        return value

    def clear_task(self, task_id: str) -> None:
        self._working.pop(task_id, None)
        if self.database.exists():
            with sqlite3.connect(self.database, timeout=2.0) as connection:
                connection.execute(
                    "DELETE FROM task_memory WHERE task_id = ?",
                    (task_id,),
                )

    def _persist(self, task_id: str, key: str, encoded: str) -> None:
        self.database.parent.mkdir(parents=True, exist_ok=True)
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.database, timeout=2.0) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS task_memory ("
                "task_id TEXT NOT NULL, memory_key TEXT NOT NULL, "
                "value_json TEXT NOT NULL, updated_at TEXT NOT NULL, "
                "PRIMARY KEY(task_id, memory_key))"
            )
            connection.execute(
                "INSERT INTO task_memory(task_id, memory_key, value_json, updated_at) "
                "VALUES (?, ?, ?, ?) ON CONFLICT(task_id, memory_key) DO UPDATE SET "
                "value_json = excluded.value_json, updated_at = excluded.updated_at",
                (task_id, key, encoded, now),
            )
            connection.execute(
                "DELETE FROM task_memory WHERE rowid NOT IN "
                "(SELECT rowid FROM task_memory ORDER BY updated_at DESC LIMIT ?)",
                (MAX_PERSISTED_ROWS,),
            )
