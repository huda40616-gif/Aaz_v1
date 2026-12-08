"""Tes F11.5: guard endpoint lokal dan integritas model inference lokal."""

import hashlib
import unittest
from pathlib import Path

from providers.freellmapi import ProviderError
from providers.local_llm import LocalLLMProvider
from runtime.config import Settings


PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = PROJECT_ROOT / "models" / "qwen2.5-0.5b-instruct-q4_0.gguf"
EXPECTED_MODEL_BYTES = 428_730_208
EXPECTED_SHA256 = (
    "7671c0c304e6ce5a7fc577bcb12aba01e2c155cc2efd29b2213c95b18edaf6ed"
)


class LoopbackGuardTests(unittest.TestCase):

    def assert_rejected(self, base_url):
        with self.assertRaises(ProviderError):
            LocalLLMProvider(Settings(provider="llama_cpp", local_base_url=base_url))

    def test_loopback_numeric_endpoints_are_accepted(self):
        for url in (
            "http://127.0.0.1:8080",
            "http://127.0.0.1:8080/v1",
            "http://[::1]:8080",
        ):
            provider = LocalLLMProvider(
                Settings(provider="llama_cpp", local_base_url=url)
            )
            self.assertIsNotNone(provider)

    def test_non_loopback_ip_is_rejected(self):
        self.assert_rejected("http://192.168.1.10:8080")
        self.assert_rejected("http://10.0.0.5:8080")
        self.assert_rejected("http://8.8.8.8:8080")

    def test_hostname_is_rejected_to_avoid_dns_rebinding(self):
        self.assert_rejected("http://localhost:8080")

    def test_https_is_rejected(self):
        self.assert_rejected("https://127.0.0.1:8080")

    def test_userinfo_query_and_fragment_are_rejected(self):
        self.assert_rejected("http://user:pass@127.0.0.1:8080")
        self.assert_rejected("http://127.0.0.1:8080/?x=1")
        self.assert_rejected("http://127.0.0.1:8080/#frag")
        self.assert_rejected("http://127.0.0.1:8080/chat")

    def test_invalid_port_is_rejected(self):
        self.assert_rejected("http://127.0.0.1:0")
        self.assert_rejected("http://127.0.0.1:70000")

    def test_malformed_url_is_rejected(self):
        self.assert_rejected("")
        self.assert_rejected("127.0.0.1:8080")
        self.assert_rejected("http://[::1")


@unittest.skipUnless(
    MODEL_PATH.is_file(),
    "GGUF model asset is not present; model integrity remains NOT_VERIFIED.",
)
class LocalModelIntegrityTests(unittest.TestCase):

    def test_model_file_exists_with_expected_size(self):
        self.assertTrue(MODEL_PATH.is_file())
        self.assertEqual(MODEL_PATH.stat().st_size, EXPECTED_MODEL_BYTES)

    def test_model_sha256_matches_approved_value(self):
        digest = hashlib.sha256()
        with MODEL_PATH.open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
        self.assertEqual(digest.hexdigest(), EXPECTED_SHA256)


if __name__ == "__main__":
    unittest.main()
