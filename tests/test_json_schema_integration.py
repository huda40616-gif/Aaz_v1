#!/usr/bin/env python3
"""Unit tests for JSON Schema integration in Single Agent."""

import sys
sys.path.insert(0, '.')

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from runtime.llm_client import LLMClient
from runtime.agent_runtime import AgentRuntime
from agents.agent_loop import AgentLoop
from providers.local_llm import LocalLLMProvider
from providers.freellmapi import FreeLLMAPI
from providers.factory import create_provider
from runtime.config import Settings
from security.policy import PolicyEngine, PolicyDecision
from security.decision_parser import DecisionParser


class _ProviderLama:
    """Provider tanpa parameter response_format (API lama)."""

    def __init__(self):
        self.calls = []

    def complete(self, model, messages, temperature=0.2, max_tokens=512):
        self.calls.append(
            {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        )
        return "jawaban-lama"


class _ProviderDenganSchema:
    """Provider yang menerima response_format; merekam kwargs."""

    def __init__(self):
        self.calls = []

    def complete(
        self,
        model,
        messages,
        temperature=0.2,
        max_tokens=512,
        **kwargs,
    ):
        self.calls.append(
            {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                **kwargs,
            }
        )
        return "jawaban-schema"


class TestLLMClientResponseFormat(unittest.TestCase):
    """Test LLMClient response_format parameter."""

    def test_complete_without_response_format(self):
        """Panggilan lama tanpa response_format harus tetap kompatibel."""
        provider = _ProviderLama()
        client = LLMClient(provider=provider, model="test-model")

        result = client.complete(
            messages=[{"role": "user", "content": "halo"}],
        )

        self.assertEqual(result, "jawaban-lama")
        self.assertEqual(provider.calls[0]["model"], "test-model")
        self.assertNotIn("response_format", provider.calls[0])

    def test_response_format_none_filtered(self):
        """response_format=None harus tidak dikirim ke provider."""
        provider = _ProviderDenganSchema()
        client = LLMClient(provider=provider, model="test-model")

        result = client.complete(
            messages=[{"role": "user", "content": "halo"}],
            response_format=None,
        )

        self.assertEqual(result, "jawaban-schema")
        self.assertNotIn("response_format", provider.calls[0])


class _StubResponse:
    content = "test response"
    model = "test-model"
    finish_reason = "stop"
    usage = None
    request_id = None


class _StubLLMClient:
    """LLM client palsu yang merekam kwargs dari AgentRuntime.ask."""

    def __init__(self):
        self.calls = []
        self.model = "test-model"

    def complete(
        self,
        messages,
        temperature=0.2,
        max_tokens=512,
        **kwargs,
    ):
        self.calls.append(
            {
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                **kwargs,
            }
        )
        return _StubResponse()


class TestAgentRuntimeResponseFormat(unittest.TestCase):
    """Test AgentRuntime.ask response_format parameter."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def _make_runtime(self):
        runtime = AgentRuntime(
            llm_client=_StubLLMClient(),
            audit_path=Path(self.temp.name) / "audit.jsonl",
            workspace=Path(self.temp.name) / "workspace",
        )
        # Audit sudah terisolasi; mock hanya menguji panggilan LLM.
        runtime.audit = Mock()
        return runtime

    def test_ask_without_response_format_compatible(self):
        """AgentRuntime.ask tanpa response_format kompatibel."""
        runtime = self._make_runtime()

        response = runtime.ask(
            messages=[{"role": "user", "content": "hai"}],
        )

        self.assertEqual(response.content, "test response")
        self.assertNotIn("response_format", runtime.llm.calls[0])

    def test_ask_response_format_none_filtered(self):
        """response_format=None harus tidak merusak pemanggilan lama."""
        runtime = self._make_runtime()

        response = runtime.ask(
            messages=[{"role": "user", "content": "hai"}],
            response_format=None,
        )

        self.assertEqual(response.content, "test response")
        self.assertNotIn("response_format", runtime.llm.calls[0])


class TestAgentLoopSchema(unittest.TestCase):
    """Test AgentLoop._build_decision_schema."""

    def setUp(self):
        from security.policy import PolicyEngine

        self.policy = PolicyEngine()
        # Runtime mock: _build_decision_schema hanya membutuhkan policy.
        self.runtime = Mock()
        self.runtime.policy = self.policy
        self.runtime.list_tools = Mock(return_value=[])
        self.loop = AgentLoop(runtime=self.runtime, max_iterations=3)

    def test_schema_with_empty_registry(self):
        """Registry kosong hanya menghasilkan alternatif final."""
        schema = self.loop._build_decision_schema(registered_tools=[])
        self.assertIn("oneOf", schema)
        self.assertEqual(len(schema["oneOf"]), 1)
        final_schema = schema["oneOf"][0]
        self.assertEqual(final_schema["type"], "object")
        self.assertIn("final", final_schema["properties"])
        self.assertEqual(final_schema["required"], ["final"])
        self.assertFalse(final_schema["additionalProperties"])

    def test_schema_with_tool_having_policy(self):
        """Tool dengan schema policy harus memiliki argumen yang valid."""
        schema = self.loop._build_decision_schema(
            registered_tools=["read_file", "write_file"]
        )
        # final + read_file + write_file
        self.assertEqual(len(schema["oneOf"]), 3)
        tool_alts = {
            alt["properties"]["tool"]["enum"][0]: alt
            for alt in schema["oneOf"][1:]
        }
        self.assertEqual(set(tool_alts), {"read_file", "write_file"})

        read_args = tool_alts["read_file"]["properties"]["arguments"]
        self.assertEqual(read_args["required"], ["path"])
        self.assertEqual(
            read_args["properties"]["path"]["type"], "string"
        )
        self.assertFalse(read_args["additionalProperties"])

    def test_schema_never_offers_disabled_mutation_tools(self):
        schema = self.loop._build_decision_schema(
            registered_tools=[
                "read_file",
                "write_file",
                "edit_file",
                "create_directory",
            ]
        )
        offered = {
            alternative["properties"]["tool"]["enum"][0]
            for alternative in schema["oneOf"][1:]
        }
        self.assertEqual(offered, {"read_file", "write_file"})

        tool_alts = {
            alternative["properties"]["tool"]["enum"][0]: alternative
            for alternative in schema["oneOf"][1:]
        }
        write_args = tool_alts["write_file"]["properties"]["arguments"]
        self.assertEqual(
            sorted(write_args["required"]), ["content", "path"]
        )
        self.assertFalse(write_args["additionalProperties"])

    def test_schema_tool_fallback_when_no_policy(self):
        """Jika tool tidak punya schema di policy, hanya final."""
        schema = self.loop._build_decision_schema(
            registered_tools=["unknown_tool"]
        )
        self.assertIn("oneOf", schema)
        self.assertEqual(len(schema["oneOf"]), 1)
        self.assertIn("final", schema["oneOf"][0]["properties"])
        self.assertNotIn("unknown_tool", str(schema))


class TestProviderCompatibility(unittest.TestCase):
    """Test provider compatibility with response_format."""

    def test_factory_local_provider(self):
        """Factory harus bisa membuat LocalLLMProvider."""
        settings = Settings(provider="llama_cpp")
        provider = create_provider(settings)
        from providers.local_llm import LocalLLMProvider
        self.assertIsInstance(provider, LocalLLMProvider)

    def test_factory_freellmapi_provider(self):
        """Factory harus bisa membuat FreeLLMAPI tanpa melakukan request."""
        settings = Settings(provider="freellmapi", api_key="test-key")
        provider = create_provider(settings)
        self.assertIsInstance(provider, FreeLLMAPI)

    def test_llm_client_without_response_format_compatible(self):
        """LLMClient pemanggilan lama tanpa response_format harus work."""
        from runtime.llm_client import LLMClient
        import inspect

        # Parameter response_format harus ada dengan default None
        sig = inspect.signature(LLMClient.complete)
        self.assertIn('response_format', sig.parameters)
        # Defaultnya harus None
        self.assertEqual(sig.parameters['response_format'].default, None)


class TestDecisionParserWithSchema(unittest.TestCase):
    """Test DecisionParser still rejects invalid patterns."""

    def test_invalid_json_rejected(self):
        """JSON tidak valid ditolak."""
        parser = DecisionParser()
        from security.json_parser import JSONParserError
        with self.assertRaises(JSONParserError):
            parser.parse("not valid json", ["read_file"])

    def test_unknown_tool_rejected(self):
        """Tool tidak terdaftar ditolak."""
        parser = DecisionParser()
        from security.json_parser import JSONParserError
        with self.assertRaises(JSONParserError):
            parser.parse('{"tool":"delete_file","arguments":{}}', ["read_file"])

    def test_extra_root_key_rejected(self):
        """Key tambahan di root JSON ditolak."""
        parser = DecisionParser()
        from security.json_parser import JSONParserError
        with self.assertRaises(JSONParserError):
            parser.parse('{"final":"OK","extra":true}', ["read_file"])

    def test_final_valid_accepted(self):
        """Final valid diterima."""
        parser = DecisionParser()
        result = parser.parse('{"final":"Halo pengguna"}', ["read_file"])
        self.assertEqual(result.kind, "final")
        self.assertEqual(result.content, "Halo pengguna")

    def test_tool_valid_accepted(self):
        """Tool valid diterima."""
        parser = DecisionParser()
        result = parser.parse(
            '{"tool":"read_file","arguments":{"path":"README.md"}}',
            ["read_file"],
        )
        self.assertEqual(result.kind, "tool")
        self.assertEqual(result.tool, "read_file")


if __name__ == '__main__':
    unittest.main()
