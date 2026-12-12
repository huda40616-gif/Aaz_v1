"""Tes mock LocalLLMProvider tanpa koneksi jaringan."""

import json
import os
import socket
import unittest
from unittest.mock import Mock, patch

from providers.freellmapi import ProviderError
from providers.local_llm import LocalLLMProvider
from runtime.config import Settings
from runtime.llm_client import LLMClient


class LocalEndpointTests(unittest.TestCase):
    def provider(self, url="http://127.0.0.1:8080"):
        return LocalLLMProvider(
            Settings(provider="llama_cpp", local_base_url=url)
        )

    def test_ipv4_loopback_is_accepted(self):
        provider = self.provider()
        self.assertEqual(provider._host, "127.0.0.1")
        self.assertEqual(provider._port, 8080)
        self.assertEqual(provider._path, "/v1/chat/completions")

    def test_ipv6_loopback_is_accepted(self):
        provider = self.provider("http://[::1]:8080")
        self.assertEqual(provider._host, "::1")
        self.assertEqual(provider._port, 8080)

    def test_non_loopback_and_ambiguous_urls_are_rejected(self):
        urls = (
            "http://example.com:8080",
            "http://192.168.1.8:8080",
            "http://localhost:8080",
            "http://user:pass@127.0.0.1:8080",
            "http://@127.0.0.1:8080",
            "https://127.0.0.1:8080",
            "http://127.0.0.1:8080/v1?next=https://example.com",
            "http://127.0.0.1:8080/v1?",
            "http://127.0.0.1:8080/v1#fragment",
            "http://127.0.0.1:8080/v1#",
            "http://127.0.0.1:8080/other",
            "http://127.0.0.1:0",
            "http://127.0.0.1:99999",
        )
        for url in urls:
            with self.subTest(url=url):
                with self.assertRaises(ProviderError):
                    self.provider(url)


class LocalRequestTests(unittest.TestCase):
    def setUp(self):
        self.provider = LocalLLMProvider(
            Settings(provider="llama_cpp")
        )

    @staticmethod
    def response(body=None, status=200):
        response = Mock()
        response.status = status
        if body is None:
            body = {
                "id": "mock-request",
                "model": "local-model",
                "choices": [{
                    "message": {"content": "jawaban lokal"},
                    "finish_reason": "stop",
                }],
                "usage": {"total_tokens": 3},
            }
        response.read.return_value = json.dumps(body).encode("utf-8")
        return response

    def test_request_format_response_normalization_and_no_auth(self):
        connection = Mock()
        connection.getresponse.return_value = self.response()
        with patch(
            "providers.local_llm.http.client.HTTPConnection",
            return_value=connection,
        ) as http_connection:
            result = self.provider.complete(
                model="local-model",
                messages=[{"role": "user", "content": "pesan sintetis"}],
                temperature=0.4,
                max_tokens=96,
            )

        http_connection.assert_called_once_with(
            "127.0.0.1", 8080, timeout=300
        )
        connection.request.assert_called_once()
        method, path = connection.request.call_args.args[:2]
        body = json.loads(connection.request.call_args.kwargs["body"])
        headers = connection.request.call_args.kwargs["headers"]
        self.assertEqual(method, "POST")
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(body["model"], "local-model")
        self.assertEqual(body["messages"][0]["content"], "pesan sintetis")
        self.assertEqual(body["temperature"], 0.4)
        self.assertEqual(body["max_tokens"], 96)
        self.assertIs(body["stream"], False)
        self.assertNotIn("Authorization", headers)
        self.assertEqual(result.content, "jawaban lokal")
        self.assertEqual(result.model, "local-model")
        self.assertEqual(result.finish_reason, "stop")

    def test_ipv6_request_uses_numeric_loopback(self):
        provider = LocalLLMProvider(
            Settings(
                provider="llama_cpp",
                local_base_url="http://[::1]:8080",
            )
        )
        connection = Mock()
        connection.getresponse.return_value = self.response()
        with patch(
            "providers.local_llm.http.client.HTTPConnection",
            return_value=connection,
        ) as http_connection:
            provider.complete("local-model", [{"role": "user", "content": "uji"}])

        self.assertEqual(http_connection.call_args.args[0], "::1")

    def test_redirect_status_is_rejected_without_following(self):
        connection = Mock()
        connection.getresponse.return_value = self.response(
            {"error": "redirect"},
            status=302,
        )
        with patch(
            "providers.local_llm.http.client.HTTPConnection",
            return_value=connection,
        ) as http_connection:
            with self.assertRaises(ProviderError):
                self.provider.complete(
                    "local-model",
                    [{"role": "user", "content": "uji sintetis"}],
                )

        http_connection.assert_called_once()
        connection.request.assert_called_once()

    def test_timeout_and_connection_refused_are_sanitized(self):
        for error in (socket.timeout(), ConnectionRefusedError()):
            with self.subTest(error=type(error).__name__):
                connection = Mock()
                connection.request.side_effect = error
                with patch(
                    "providers.local_llm.http.client.HTTPConnection",
                    return_value=connection,
                ):
                    with self.assertRaises(ProviderError):
                        self.provider.complete(
                            "local-model",
                            [{"role": "user", "content": "uji sintetis"}],
                        )

    def test_http_error_is_rejected(self):
        connection = Mock()
        connection.getresponse.return_value = self.response(
            {"error": "mock"},
            status=503,
        )
        with patch(
            "providers.local_llm.http.client.HTTPConnection",
            return_value=connection,
        ):
            with self.assertRaisesRegex(ProviderError, "HTTP 503"):
                self.provider.complete(
                    "local-model",
                    [{"role": "user", "content": "uji sintetis"}],
                )

    def test_oversized_response_is_rejected(self):
        connection = Mock()
        response = Mock()
        response.status = 200
        response.read.return_value = b"x" * (8 * 1024 * 1024 + 1)
        connection.getresponse.return_value = response
        with patch(
            "providers.local_llm.http.client.HTTPConnection",
            return_value=connection,
        ):
            with self.assertRaisesRegex(ProviderError, "melebihi batas"):
                self.provider.complete(
                    "local-model",
                    [{"role": "user", "content": "uji sintetis"}],
                )

    def test_local_provider_error_does_not_fallback(self):
        connection = Mock()
        connection.request.side_effect = ConnectionRefusedError()
        with patch(
            "providers.local_llm.http.client.HTTPConnection",
            return_value=connection,
        ):
            with self.assertRaises(ProviderError):
                self.provider.complete(
                    "local-model",
                    [{"role": "user", "content": "uji sintetis"}],
                )

    def test_invalid_json_empty_response_and_missing_fields_fail(self):
        cases = (
            b"not-json",
            b"",
            json.dumps({"choices": []}).encode("utf-8"),
            json.dumps({"choices": [{"message": {}}]}).encode("utf-8"),
            json.dumps({"choices": [{"message": {"content": ""}}]}).encode("utf-8"),
            json.dumps({"choices": [{"message": {"content": 42}}]}).encode("utf-8"),
        )
        for body in cases:
            with self.subTest(body=body[:20]):
                with self.assertRaises(ProviderError):
                    self.provider._parse_response(body, "local-model")

    def test_wrong_optional_response_field_types_fail(self):
        cases = (
            {"model": 7},
            {"choices": [{"message": {"content": "ok"}, "finish_reason": 7}]},
            {"usage": "invalid"},
            {"id": 7},
        )
        for extra in cases:
            body = {
                "model": "local-model",
                "choices": [{
                    "message": {"content": "ok"},
                    "finish_reason": "stop",
                }],
                **extra,
            }
            with self.subTest(extra=extra):
                with self.assertRaises(ProviderError):
                    self.provider._parse_response(
                        json.dumps(body).encode("utf-8"),
                        "local-model",
                    )

    def test_llm_client_uses_local_provider_contract(self):
        connection = Mock()
        connection.getresponse.return_value = self.response()
        client = LLMClient(provider=self.provider, model="local-model")
        with patch(
            "providers.local_llm.http.client.HTTPConnection",
            return_value=connection,
        ):
            result = client.complete(
                [{"role": "user", "content": "uji sintetis"}],
                max_tokens=32,
            )
        self.assertEqual(result.content, "jawaban lokal")


class LocalCredentialConfigTests(unittest.TestCase):
    def test_default_provider_is_freellmapi_with_long_timeout(self):
        # Keputusan Owner: jalur AI utama FreeLLMAPI :3001 -> llama lokal,
        # timeout default >=300 detik untuk inferensi lokal yang lambat.
        with patch.dict(os.environ, {}, clear=True):
            settings = Settings.from_env()

        self.assertEqual(settings.provider, "freellmapi")
        self.assertEqual(settings.base_url, "http://127.0.0.1:3001/v1")
        self.assertGreaterEqual(settings.timeout_seconds, 300)
        self.assertIsNone(settings.api_key)

    def test_local_settings_do_not_read_freellmapi_key(self):
        original_getenv = os.getenv
        with patch.dict(
            os.environ,
            {
                "AAZ_PROVIDER": "llama_cpp",
                "LLAMA_CPP_BASE_URL": "http://127.0.0.1:8080",
                "FREELLMAPI_API_KEY": "synthetic-test-value",
            },
            clear=True,
        ), patch("runtime.config.os.getenv", wraps=original_getenv) as getenv:
            settings = Settings.from_env()

        self.assertEqual(settings.provider, "llama_cpp")
        self.assertEqual(settings.local_base_url, "http://127.0.0.1:8080")
        self.assertIsNone(settings.api_key)
        self.assertNotIn(
            "FREELLMAPI_API_KEY",
            [call.args[0] for call in getenv.call_args_list],
        )

    def test_freellmapi_settings_still_load_key_when_selected(self):
        with patch.dict(
            os.environ,
            {
                "AAZ_PROVIDER": "freellmapi",
                "FREELLMAPI_API_KEY": "synthetic-test-value",
            },
            clear=True,
        ):
            settings = Settings.from_env()

        self.assertEqual(settings.api_key, "synthetic-test-value")
