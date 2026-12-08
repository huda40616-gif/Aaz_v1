"""Pengujian integrasi factory dan LLM client."""

import unittest
from unittest.mock import Mock

from runtime.config import Settings
from runtime.llm_client import LLMClient
from providers.factory import create_provider
from providers.freellmapi import FreeLLMAPI, ProviderError
from providers.local_llm import LocalLLMProvider


class ProviderFactoryTests(unittest.TestCase):

    def test_factory_selects_freellmapi(self):
        settings = Settings(
            provider="freellmapi",
            api_key="test-key",
        )

        provider = create_provider(settings)

        self.assertIsInstance(provider, FreeLLMAPI)

    def test_factory_selects_local_llm_provider(self):
        settings = Settings(provider="llama_cpp")
        provider = create_provider(settings)
        self.assertIsInstance(provider, LocalLLMProvider)

    def test_factory_rejects_unknown_provider(self):
        settings = Settings(provider="unknown")
        with self.assertRaises(ProviderError):
            create_provider(settings)


class LLMClientTests(unittest.TestCase):

    def test_client_sends_request_to_provider(self):
        fake_provider = Mock()
        fake_provider.complete.return_value = Mock(
            content="Tes berhasil"
        )

        client = LLMClient(
            provider=fake_provider,
            model="test-model",
        )

        result = client.complete(
            messages=[
                {"role": "user", "content": "Halo"}
            ],
            max_tokens=64,
        )

        self.assertEqual(result.content, "Tes berhasil")

        fake_provider.complete.assert_called_once_with(
            model="test-model",
            messages=[
                {"role": "user", "content": "Halo"}
            ],
            temperature=0.2,
            max_tokens=64,
        )

    def test_client_rejects_empty_messages(self):
        client = LLMClient(
            provider=Mock(),
            model="test-model",
        )

        with self.assertRaises(ValueError):
            client.complete(messages=[])

    def test_client_rejects_invalid_token_limit(self):
        client = LLMClient(
            provider=Mock(),
            model="test-model",
        )

        with self.assertRaises(ValueError):
            client.complete(
                messages=[{"role": "user", "content": "Halo"}],
                max_tokens=0,
            )


if __name__ == "__main__":
    unittest.main()
