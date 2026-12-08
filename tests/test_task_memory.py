"""Tes memory per-task F9, termasuk isolasi dan validasi persistent memory."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from memory.task_memory import (
    MAX_TASK_KEYS,
    MemoryError,
    TaskMemory,
)


class TaskMemoryTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "memory.sqlite3"
        self.memory = TaskMemory(self.db)

    def test_task_isolation(self):
        self.memory.remember("task-a", "hasil", {"value": 1})
        self.memory.remember("task-b", "hasil", {"value": 2})

        self.assertEqual(
            self.memory.recall("task-a", "hasil"),
            {"value": 1},
        )
        self.assertEqual(
            self.memory.recall("task-b", "hasil"),
            {"value": 2},
        )
        self.assertIsNone(self.memory.recall("task-c", "hasil"))

    def test_clear_task_does_not_affect_other_task(self):
        self.memory.remember("task-a", "hasil", "A")
        self.memory.remember("task-b", "hasil", "B")

        self.memory.clear_task("task-a")

        self.assertIsNone(self.memory.recall("task-a", "hasil"))
        self.assertEqual(self.memory.recall("task-b", "hasil"), "B")

    def test_oldest_keys_are_evicted_within_limit(self):
        for index in range(MAX_TASK_KEYS + 5):
            self.memory.remember("task-a", f"key-{index}", index)

        bucket = self.memory._working["task-a"]
        self.assertEqual(len(bucket), MAX_TASK_KEYS)
        self.assertNotIn("key-0", bucket)
        self.assertIn(f"key-{MAX_TASK_KEYS + 4}", bucket)

    def test_secret_key_and_value_are_rejected(self):
        with self.assertRaises(MemoryError):
            self.memory.remember("task-a", "api_key", "nilai")

        with self.assertRaises(MemoryError):
            self.memory.remember(
                "task-a",
                "hasil",
                "api_key=abcdef123456",
            )

    def test_oversized_value_is_rejected(self):
        with self.assertRaises(MemoryError):
            self.memory.remember("task-a", "hasil", "A" * 9000)

    def test_persistent_memory_round_trip_and_clear(self):
        self.memory.remember(
            "task-a",
            "ringkasan",
            {"status": "completed"},
            persistent=True,
        )

        reloaded = TaskMemory(self.db)
        self.assertEqual(
            reloaded.recall("task-a", "ringkasan", persistent=True),
            {"status": "completed"},
        )

        reloaded.clear_task("task-a")
        self.assertIsNone(
            TaskMemory(self.db).recall(
                "task-a",
                "ringkasan",
                persistent=True,
            )
        )

    def test_persistent_rows_are_retained_within_limit(self):
        from unittest.mock import patch

        with patch("memory.task_memory.MAX_PERSISTED_ROWS", 5):
            for index in range(10):
                self.memory.remember(
                    f"task-{index}",
                    "ringkasan",
                    {"index": index},
                    persistent=True,
                )

        with sqlite3.connect(self.db) as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM task_memory"
            ).fetchone()[0]

        self.assertLessEqual(count, 5)
        self.assertGreater(count, 0)

    def test_tampered_persistent_value_is_rejected(self):
        self.memory.remember(
            "task-a",
            "ringkasan",
            {"status": "completed"},
            persistent=True,
        )

        with sqlite3.connect(self.db) as connection:
            connection.execute(
                "UPDATE task_memory SET value_json = ? "
                "WHERE task_id = ? AND memory_key = ?",
                (json.dumps("api_key=abcdef123456"), "task-a", "ringkasan"),
            )

        with self.assertRaises(MemoryError):
            TaskMemory(self.db).recall(
                "task-a",
                "ringkasan",
                persistent=True,
            )


if __name__ == "__main__":
    unittest.main()
