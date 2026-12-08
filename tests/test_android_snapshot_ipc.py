import json
import os
import socket
import sys
import threading
import unittest
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runtime.android_snapshot_ipc import (
    AndroidSnapshotIpcServer,
    SnapshotIpcError,
    build_runtime_snapshot,
)
from runtime.agent_runtime import AgentRuntime


class Status(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"


@dataclass
class FakeTask:
    id: str
    status: Status
    created_at: str
    updated_at: str
    description: str = "SENSITIVE SYNTHETIC TASK BODY"
    result: str = "SENSITIVE SYNTHETIC RESULT"
    metadata: dict | None = None


class FakeTasks:
    def __init__(self, tasks):
        self._tasks = tasks

    def list_tasks(self):
        return list(self._tasks)


class FakeRuntime:
    def __init__(self, tasks):
        self.tasks = FakeTasks(tasks)


class AndroidSnapshotIpcTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc).isoformat()
        self.runtime = FakeRuntime([
            FakeTask("task-active", Status.RUNNING, self.now, self.now),
            FakeTask("task-done", Status.COMPLETED, self.now, self.now),
        ])

    def test_snapshot_contains_only_bounded_status_projection(self):
        snapshot = build_runtime_snapshot(self.runtime)

        self.assertEqual(snapshot["version"], 1)
        self.assertEqual(snapshot["runtime_state"], "RUNNING")
        self.assertEqual(len(snapshot["active_tasks"]), 1)
        self.assertEqual(snapshot["active_tasks"][0]["id"], "task-active")
        self.assertEqual(snapshot["health_metrics"]["total_task_count"], 2)
        serialized = json.dumps(snapshot)
        self.assertNotIn("SENSITIVE SYNTHETIC", serialized)
        self.assertEqual(
            set(snapshot),
            {
                "version", "timestamp", "runtime_state", "active_tasks",
                "health_metrics", "error_state",
            },
        )

    def _server(self, allowed_uid=None):
        uid = os.getuid() if allowed_uid is None else allowed_uid
        if uid == 0:
            self.skipTest("Test tidak dijalankan sebagai root.")
        name = "aaz.test." + uuid4().hex
        server = AndroidSnapshotIpcServer(
            self.runtime,
            allowed_peer_uid=uid,
            socket_name=name,
        )
        return server, name

    def _exchange(self, socket_name, request):
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            client.connect("\0" + socket_name)
            client.sendall(request + b"\n")
            response = bytearray()
            while True:
                try:
                    part = client.recv(4096)
                except ConnectionResetError:
                    break
                if not part:
                    break
                response.extend(part)
                if b"\n" in response:
                    break
            return bytes(response)
        finally:
            client.close()

    def test_authenticated_peer_can_read_snapshot_only(self):
        server, name = self._server()
        worker = threading.Thread(target=server.serve_once)
        worker.start()
        try:
            response = self._exchange(
                name,
                b'{"version":1,"type":"snapshot.read"}',
            )
            diagnostics = server.diagnostics()
        finally:
            worker.join(timeout=3)
            server.close()

        data = json.loads(response.decode("utf-8"))
        self.assertEqual(data["runtime_state"], "RUNNING")
        self.assertNotIn("SENSITIVE SYNTHETIC", response.decode("utf-8"))
        self.assertEqual(diagnostics["authenticated_connections"], 1)
        self.assertEqual(diagnostics["last_error_code"], "none")

    def test_non_read_operation_fails_closed(self):
        server, name = self._server()
        worker = threading.Thread(target=server.serve_once)
        worker.start()
        try:
            response = self._exchange(
                name,
                b'{"version":1,"type":"task.run"}',
            )
        finally:
            worker.join(timeout=3)
            server.close()

        self.assertEqual(
            json.loads(response.decode("utf-8")),
            {"error": "request_rejected"},
        )

    def test_wrong_pinned_uid_receives_no_snapshot(self):
        current_uid = os.getuid()
        if current_uid == 0:
            self.skipTest("Test tidak dijalankan sebagai root.")
        server, name = self._server(current_uid + 1)
        worker = threading.Thread(target=server.serve_once)
        worker.start()
        try:
            response = self._exchange(
                name,
                b'{"version":1,"type":"snapshot.read"}',
            )
            diagnostics = server.diagnostics()
        finally:
            worker.join(timeout=3)
            server.close()
        self.assertEqual(response, b"")
        self.assertEqual(diagnostics["rejected_peer_uids"], 1)
        self.assertEqual(diagnostics["last_error_code"], "peer_uid_mismatch")
        self.assertEqual(diagnostics["last_peer_uid"], current_uid)

    def test_uid_must_be_explicitly_configured(self):
        with self.assertRaises(SnapshotIpcError):
            AndroidSnapshotIpcServer(
                self.runtime,
                allowed_peer_uid=-1,
                socket_name="aaz.invalid.test",
            )

    def test_runtime_factory_is_opt_in_and_returns_read_only_server(self):
        if os.getuid() == 0:
            self.skipTest("Test tidak dijalankan sebagai root.")
        name = "aaz.factory." + uuid4().hex
        server = AgentRuntime.create_android_snapshot_ipc_server(
            self.runtime,
            allowed_peer_uid=os.getuid(),
            socket_name=name,
        )
        self.assertIsInstance(server, AndroidSnapshotIpcServer)
        server.close()

    def test_duplicate_json_keys_are_rejected(self):
        server, name = self._server()
        worker = threading.Thread(target=server.serve_once)
        worker.start()
        try:
            response = self._exchange(
                name,
                b'{"version":1,"version":1,"type":"snapshot.read"}',
            )
        finally:
            worker.join(timeout=3)
            server.close()
        self.assertEqual(
            json.loads(response.decode("utf-8")),
            {"error": "request_rejected"},
        )


if __name__ == "__main__":
    unittest.main()
