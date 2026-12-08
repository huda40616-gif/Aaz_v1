import io
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runtime.cli import run_chatbot


class FakeSnapshotServer:
    def __init__(self):
        self.stop_event = threading.Event()

    def serve_forever(self):
        self.stop_event.wait()

    def close(self):
        self.stop_event.set()

    def diagnostics(self):
        return {
            "socket_name": "aaz.runtime.snapshot.v1",
            "allowed_peer_uid": 10123,
            "bound": True,
            "accepted_connections": 0,
            "authenticated_connections": 0,
            "rejected_peer_uids": 0,
            "rejected_requests": 0,
            "last_peer_uid": None,
            "last_error_code": "none",
        }


class FakeRuntime:
    def __init__(self):
        self.created_uids = []
        self.server = None
        self.servers = []

    def create_android_snapshot_ipc_server(self, *, allowed_peer_uid):
        self.created_uids.append(allowed_peer_uid)
        self.server = FakeSnapshotServer()
        self.servers.append(self.server)
        return self.server


class FakeLoop:
    def __init__(self):
        self.runtime = FakeRuntime()


class AndroidIpcCliTests(unittest.TestCase):
    def run_commands(self, commands):
        loop = FakeLoop()
        output = io.StringIO()
        iterator = iter(commands)
        with redirect_stdout(output):
            run_chatbot(loop=loop, input_fn=lambda _prompt: next(iterator))
        return loop, output.getvalue()

    def test_ipc_is_not_started_automatically(self):
        loop, output = self.run_commands([
            "/android-ipc status",
            "/exit",
        ])
        self.assertEqual(loop.runtime.created_uids, [])
        self.assertIn("manual start required", output)

    def test_listener_requires_verified_uid_and_can_be_stopped(self):
        loop, output = self.run_commands([
            "/android-ipc start invalid",
            "/android-ipc start 10123",
            "/android-ipc status",
            "/android-ipc stop",
            "/android-ipc start 10123",
            "/exit",
        ])
        self.assertEqual(loop.runtime.created_uids, [10123, 10123])
        self.assertIn("UID desimal positif", output)
        self.assertIn("Android IPC aktif (snapshot.read saja)", output)
        self.assertIn("Rejected peer UID", output)
        self.assertIn("Android IPC dihentikan.", output)
        self.assertTrue(all(server.stop_event.is_set()
                            for server in loop.runtime.servers))

    def test_uid_range_is_enforced_before_server_creation(self):
        loop, output = self.run_commands([
            "/android-ipc start 0",
            "/android-ipc start 999999999999",
            "/exit",
        ])
        self.assertEqual(loop.runtime.created_uids, [])
        self.assertIn("UID di luar rentang", output)


if __name__ == "__main__":
    unittest.main()
