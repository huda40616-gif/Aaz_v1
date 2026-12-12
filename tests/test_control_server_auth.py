"""Control server v2 wajib fail-closed Bearer auth (remediasi P0)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import os

from self_management.control_server import AazControlServer
from self_management.store import SelfManagementStore

TOKEN = "test-token-control-auth-123456"


class ControlServerAuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "workspace").mkdir()
        self.store = SelfManagementStore(root / "sm.sqlite3")
        self.server = AazControlServer(
            host="127.0.0.1", port=0, repo_root=root,
            store=self.store, token=TOKEN)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_no_token_refuses_to_start(self) -> None:
        with patch.dict(os.environ, {}, clear=True), \
                patch("self_management.control_server.pathlib.Path.home",
                      return_value=Path(self.tmp.name)):
            with self.assertRaises(ValueError):
                AazControlServer(host="127.0.0.1", port=0,
                                 repo_root=self.tmp.name, store=self.store)

    def test_get_without_and_with_wrong_token_is_401(self) -> None:
        for header in (None, "Bearer salah-token-123456789", "Basic abc"):
            code, payload = self.server.handle_get("/v2/departments", header)
            self.assertEqual(code, 401)
            self.assertFalse(payload["ok"])

    def test_post_delete_without_token_is_401_and_never_executes(self) -> None:
        for path in ("/v2/heal", "/v2/approvals/delete/propose",
                     "/v2/approvals/delete/abc/approve",
                     "/v2/approvals/delete/abc/execute"):
            code, _ = self.server.handle_post(
                path, {"owner_id": "penyerang"}, None)
            self.assertEqual(code, 401, path)

    def test_valid_token_allows_read_endpoints(self) -> None:
        code, payload = self.server.handle_get(
            "/v2/departments", f"Bearer {TOKEN}")
        self.assertEqual(code, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(len(payload["departments"]), 6)


if __name__ == "__main__":
    unittest.main()
