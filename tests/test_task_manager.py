"""Tes antrean dan siklus hidup task F9/F10."""

import unittest

from runtime.task_manager import (
    MAX_QUEUE_SIZE,
    TaskError,
    TaskManager,
    TaskStatus,
)


class TaskManagerQueueTests(unittest.TestCase):

    def setUp(self):
        self.manager = TaskManager()

    def test_fifo_order(self):
        first = self.manager.create_task("Pertama")
        second = self.manager.create_task("Kedua")

        self.manager.enqueue_task(first.id)
        self.manager.enqueue_task(second.id)

        self.assertEqual(
            self.manager.dequeue_task().id,
            first.id,
        )
        self.assertEqual(
            self.manager.dequeue_task().id,
            second.id,
        )
        self.assertIsNone(self.manager.dequeue_task())

    def test_duplicate_enqueue_is_rejected(self):
        task = self.manager.create_task("Tugas")
        self.manager.enqueue_task(task.id)

        with self.assertRaises(TaskError):
            self.manager.enqueue_task(task.id)

    def test_non_pending_task_cannot_be_enqueued(self):
        task = self.manager.create_task("Tugas")
        self.manager.transition(task.id, TaskStatus.PLANNING)

        with self.assertRaises(TaskError):
            self.manager.enqueue_task(task.id)

    def test_queue_size_is_bounded(self):
        tasks = [
            self.manager.create_task(f"Tugas {index}")
            for index in range(MAX_QUEUE_SIZE)
        ]
        for task in tasks:
            self.manager.enqueue_task(task.id)

        overflow = self.manager.create_task("Berlebih")

        with self.assertRaises(TaskError):
            self.manager.enqueue_task(overflow.id)

        self.assertEqual(len(self.manager.queued_tasks()), MAX_QUEUE_SIZE)

    def test_cancelled_task_is_skipped_when_dequeued(self):
        first = self.manager.create_task("Dibatalkan")
        second = self.manager.create_task("Dilanjutkan")

        self.manager.enqueue_task(first.id)
        self.manager.enqueue_task(second.id)
        self.manager.cancel_task(first.id)

        self.assertEqual(
            self.manager.dequeue_task().id,
            second.id,
        )

    def test_cancel_is_idempotent_but_not_for_completed(self):
        task = self.manager.create_task("Tugas")
        self.manager.transition(task.id, TaskStatus.PLANNING)
        self.manager.transition(task.id, TaskStatus.RUNNING)
        self.manager.transition(task.id, TaskStatus.COMPLETED)

        with self.assertRaises(TaskError):
            self.manager.cancel_task(task.id)

        cancelled = self.manager.create_task("Batal")
        self.manager.cancel_task(cancelled.id)
        self.assertEqual(
            self.manager.cancel_task(cancelled.id).status,
            TaskStatus.CANCELLED,
        )


if __name__ == "__main__":
    unittest.main()
