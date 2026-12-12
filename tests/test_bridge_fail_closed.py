"""Bridge daemon: tidak ada default key, fail-closed tanpa key Owner."""

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "bridge_daemon", REPO / "termux-bridge" / "bridge_daemon.py")
bridge = importlib.util.module_from_spec(SPEC)
sys.modules["bridge_daemon"] = bridge
SPEC.loader.exec_module(bridge)


class BridgeFailClosedTests(unittest.TestCase):
    def test_no_literal_default_key_in_source(self) -> None:
        source = (REPO / "termux-bridge" / "bridge_daemon.py").read_text(
            encoding="utf-8")
        self.assertNotIn("DEFAULT_PROXY_API_KEY", source)

    def test_from_env_refuses_without_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {"HOME": tmp}, clear=True):
            with self.assertRaises(RuntimeError):
                bridge.BridgeConfig.from_env()

    def test_from_env_accepts_owner_env_key(self) -> None:
        with patch.dict(os.environ,
                        {"AAZ_PROXY_API_KEY": "synthetic-test-key"},
                        clear=True):
            config = bridge.BridgeConfig.from_env()
        self.assertEqual(config.proxy_api_key, "synthetic-test-key")


if __name__ == "__main__":
    unittest.main()
