#!/usr/bin/env python3
"""Audit tes JSON Schema integrasi Single Agent — satu tempat untuk klaim 1 sampai 11."""

import sys
sys.path.insert(0, '.')

import unittest
from unittest.mock import Mock

from runtime.agent_runtime import AgentRuntime
from agents.agent_loop import AgentLoop
from security.policy import PolicyEngine, PolicyDecision
from security.json_parser import JSONParserError
from providers.local_llm import LocalLLMProvider
from providers.freellmapi import FreeLLMAPI, ProviderError
from providers.factory import create_provider
from runtime.config import Settings
from runtime.llm_client import LLMClient


class TestJSaaS(unittest.TestCase):
    """JSON Schema Single Agent Audit."""

    def setUp(self):
        self.policy = PolicyEngine()
        # Runtime mock: inject policy, hindari signature AgentRuntime lama
        self.mock_runtime = Mock()
        self.mock_runtime.policy = self.policy
        self.mock_runtime.registry = Mock()
        self.mock_runtime.registry.list_tools.return_value = []
        self.mock_runtime.tasks = Mock()
        self.mock_runtime.audit = Mock()
        self.mock_runtime.approve = Mock()
        self.mock_runtime.approvals = Mock()

        self.loop = AgentLoop(
            runtime=self.mock_runtime,
            max_iterations=3,
        )

    # --- Klaim 1: Schema final selalu ada ---
    def test_claim_1_schema_ada(self):
        schema = self.loop._build_decision_schema(registered_tools=[])
        # Bentuk tingkat atas yang disepakati: {"oneOf": [...]} tanpa "type".
        self.assertIn("oneOf", schema)
        self.assertNotIn("type", schema)
        # Alternatif pertama harus schema final.
        final_schema = schema["oneOf"][0]
        self.assertEqual(final_schema["type"], "object")
        self.assertIn("final", final_schema["properties"])
        self.assertEqual(
            final_schema["properties"]["final"]["type"], "string"
        )
        self.assertEqual(final_schema["required"], ["final"])
        self.assertFalse(final_schema["additionalProperties"])

    # --- Klaim 2: Tool tidak terdaftar tidak muncul ---
    def test_claim_2_tool_tidak_terdaftar(self):
        schema = self.loop._build_decision_schema(registered_tools=["unknown_tool"])
        # unknown_tool tidak punya schema di policy, jadi hanya final.
        self.assertIn("oneOf", schema)
        self.assertEqual(len(schema["oneOf"]), 1)
        final_schema = schema["oneOf"][0]
        self.assertIn("final", final_schema["properties"])
        self.assertEqual(final_schema["required"], ["final"])
        self.assertFalse(final_schema["additionalProperties"])
        self.assertNotIn("unknown_tool", str(schema))

    # --- Klaim 3: Tool tanpa policy tidak muncul ---
    def test_claim_3_tool_dengan_policy(self):
        # policy SCHEMAS ada di setUp, test siapkan tool punya schema
        self.policy.SCHEMAS["read_file"] = {
            "required": {"path": str},
            "optional": {},
            "decision": PolicyDecision.ALLOW,
        }
        schema = self.loop._build_decision_schema(registered_tools=["read_file"])
        self.assertIn("oneOf", schema)
        # Harus ada 2: final + read_file
        self.assertEqual(len(schema["oneOf"]), 2)

    # --- Klaim 4: Nama tool dibatasi ---
    def test_claim_4_nama_tool_dibatasi(self):
        self.policy.SCHEMAS["read_file"] = {
            "required": {"path": str},
            "optional": {},
            "decision": PolicyDecision.ALLOW,
        }
        schema = self.loop._build_decision_schema(registered_tools=["read_file"])
        # Cek ada enum di properti tool
        oa = schema["oneOf"]
        tool_schema = oa[1]  # alternatif kedua (after final)
        self.assertIn("enum", tool_schema["properties"]["tool"])
        self.assertEqual(tool_schema["properties"]["tool"]["enum"], ["read_file"])

    # --- Klaim 5: Argumen wajib ada di arguments.required ---
    def test_claim_5_argumen_wajib(self):
        self.policy.SCHEMAS["read_file"] = {
            "required": {"path": str},
            "optional": {},
            "decision": PolicyDecision.ALLOW,
        }
        schema = self.loop._build_decision_schema(registered_tools=["read_file"])
        oa = schema["oneOf"]
        args_schema = oa[1]["properties"]["arguments"]
        # Harus ada properti "required" di dalam arguments
        self.assertIn("required", args_schema)
        self.assertEqual(args_schema["required"], ["path"])

    # --- Klaim 6: Argumen opsional ada ---
    def test_claim_6_argumen_opsional(self):
        self.policy.SCHEMAS["edit_file"] = {
            "required": {"path": str, "old_text": str, "new_text": str},
            "optional": {"replace_all": bool},
            "decision": PolicyDecision.REQUIRE_APPROVAL,
        }
        schema = self.loop._build_decision_schema(registered_tools=["edit_file"])
        oa = schema["oneOf"]
        args_schema = oa[1]["properties"]["arguments"]
        self.assertIn("replace_all", args_schema["properties"])

    # --- Klaim 7: Tipe JSON Schema valid ---
    def test_claim_7_tipe_json_valid(self):
        self.policy.SCHEMAS["read_file"] = {
            "required": {"path": str},
            "optional": {},
            "decision": PolicyDecision.ALLOW,
        }
        schema = self.loop._build_decision_schema(registered_tools=["read_file"])
        oa = schema["oneOf"]
        args_schema = oa[1]["properties"]["arguments"]
        path_schema = args_schema["properties"]["path"]
        self.assertEqual(path_schema["type"], "string")

    # --- Klaim 8: Additional properties ditolak ---
    def test_claim_8_tambahan_ditolak(self):
        self.policy.SCHEMAS["read_file"] = {
            "required": {"path": str},
            "optional": {},
            "decision": PolicyDecision.ALLOW,
        }
        schema = self.loop._build_decision_schema(registered_tools=["read_file"])
        oa = schema["oneOf"]
        # cek additionalProperties di tool schema
        tool_s = oa[1]
        self.assertFalse(tool_s["properties"]["arguments"]["additionalProperties"])

    # --- Klaim 9: Registry kosong hanya final ---
    def test_claim_9_registry_kosong(self):
        schema = self.loop._build_decision_schema(registered_tools=[])
        # Hanya satu item di oneOf: final
        self.assertEqual(len(schema["oneOf"]), 1)
        self.assertEqual(schema["oneOf"][0]["properties"]["final"]["type"], "string")

    # --- Klaim 10: Provider lama tanpa response_format ---
    def test_claim_10_provider_lama_tanpa_schema(self):
        # Provider lama yang tidak menerima response_format tetap bekerja
        # ketika LLMClient.complete dipanggil tanpa response_format.
        import inspect

        class _ProviderLama:
            def __init__(self):
                self.calls = []

            def complete(
                self,
                model,
                messages,
                temperature=0.2,
                max_tokens=512,
            ):
                self.calls.append(
                    {
                        "model": model,
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    }
                )
                return "jawaban-lama"

        provider = _ProviderLama()
        client = LLMClient(provider=provider, model="test")

        sig = inspect.signature(client.complete)
        self.assertIn("response_format", sig.parameters)

        result = client.complete(
            messages=[{"role": "user", "content": "hai"}],
        )
        self.assertEqual(result, "jawaban-lama")
        self.assertEqual(provider.calls[0]["model"], "test")
        # Tidak ada response_format yang diteruskan ke provider lama.
        self.assertEqual(
            set(provider.calls[0]),
            {"model", "messages", "temperature", "max_tokens"},
        )

    # --- Klaim 11: Provider tanpa dukungan response_format dilempar eksplisit ---
    def test_claim_11_provider_tidak_dukung(self):
        # Verifikasi bahwa apabila response_format dikirim ke provider yang tidak support,
        # ValueError dilempar dengan pesan eksplisit, bukan TypeError generik.
        import inspect

        sig = inspect.signature(LLMClient.complete)
        # Pastikan response_format ada di signature
        self.assertIn("response_format", sig.parameters)

        # Cek FreeLLMAPI signature (tidak punya response_format)
        fsig = inspect.signature(FreeLLMAPI.complete)
        self.assertNotIn("response_format", fsig.parameters)

        # Pakai instance tanpa __init__ agar tidak menyentuh konfigurasi/rahasia.
        provider = FreeLLMAPI.__new__(FreeLLMAPI)
        client = LLMClient(provider=provider, model="test")
        with self.assertRaises(ValueError) as ctx:
            client.complete(
                messages=[{"role": "user", "content": "uji"}],
                response_format={"type": "object"},
            )
        self.assertIn("response_format", str(ctx.exception))

    # --- D1: Kasus negatif - tool tidak dikenal ---
    def test_d1_tool_tidak_dikenal(self):
        # Tool tak dikenal diabaikan, konsisten dengan klaim 2 (bukan ValueError).
        schema = self.loop._build_decision_schema(
            registered_tools=["unknown_tool"]
        )
        self.assertNotIn("unknown_tool", str(schema))
        self.assertIn("oneOf", schema)
        self.assertEqual(len(schema["oneOf"]), 1)
        self.assertIn("final", schema["oneOf"][0]["properties"])

    # --- D1: required hilang ---
    def test_d1_required_hilang(self):
        # Jika required dict kosong, schema tetap valid (tidak crash)
        schema = self.loop._build_decision_schema(registered_tools=[])
        self.assertIn("oneOf", schema)
        final_schema = schema["oneOf"][0]
        self.assertIn("final", final_schema["properties"])
        self.assertEqual(final_schema["required"], ["final"])
        self.assertFalse(final_schema["additionalProperties"])

    # --- D1: tipe tidak dikenal ---
    def test_d1_tipe_tidak_dikenal(self):
        # Jika tipe argumen tidak dalam peta _PYTYPE_TO_JSONSCHEMA, harus ValueError
        # Test dengan menyisipkan schema dengan tipe aneh
        self.policy.SCHEMAS["weird_tool"] = {
            "required": {"x": object},  # object tidak di-map
            "optional": {},
            "decision": PolicyDecision.ALLOW,
        }
        with self.assertRaises(ValueError):
            self.loop._build_decision_schema(registered_tools=["weird_tool"])

    # --- D1: schema kosong ---
    def test_d1_schema_kosong(self):
        schema = self.loop._build_decision_schema(registered_tools=[])
        self.assertIn("oneOf", schema)
        self.assertEqual(len(schema["oneOf"]), 1)
        final_schema = schema["oneOf"][0]
        self.assertEqual(final_schema["type"], "object")
        self.assertIn("final", final_schema["properties"])
        self.assertEqual(
            final_schema["properties"]["final"]["type"], "string"
        )
        self.assertEqual(final_schema["required"], ["final"])
        self.assertFalse(final_schema["additionalProperties"])

    # --- D1: tool tanpa argumen wajib tidak menambahkan "required" kosong ---
    def test_d1_required_kosong_tidak_ditambahkan(self):
        # list_directory punya required {} dan optional {"path": str}.
        schema = self.loop._build_decision_schema(
            registered_tools=["list_directory"]
        )
        self.assertEqual(len(schema["oneOf"]), 2)
        args_schema = schema["oneOf"][1]["properties"]["arguments"]
        self.assertNotIn("required", args_schema)
        self.assertIn("path", args_schema["properties"])
        self.assertFalse(args_schema["additionalProperties"])

    # --- D1: respons bukan JSON ---
    def test_d1_respons_bukan_json(self):
        # Test DecisionParser masih reject
        from security.decision_parser import DecisionParser
        parser = DecisionParser(policy=self.policy)
        with self.assertRaises(JSONParserError):
            parser.parse("sampah", ["read_file"])

    # --- G5: DecisionParser menolak seluruh input tidak aman ---
    def test_g5_decision_parser_rejects_unsafe_inputs(self):
        from security.decision_parser import DecisionParser

        parser = DecisionParser(policy=self.policy)
        cases = {
            "json_malformed": ("bukan json", ["read_file"]),
            "tool_tidak_terdaftar": (
                '{"tool":"delete_file","arguments":{}}',
                ["read_file"],
            ),
            "tool_tanpa_policy": (
                '{"tool":"ghost_tool","arguments":{}}',
                ["ghost_tool"],
            ),
            "argumen_tidak_dikenal": (
                '{"tool":"read_file","arguments":'
                '{"path":"README.md","extra":1}}',
                ["read_file"],
            ),
            "argumen_wajib_hilang": (
                '{"tool":"read_file","arguments":{}}',
                ["read_file"],
            ),
            "duplikat_key": (
                '{"tool":"read_file","arguments":'
                '{"path":"a","path":"b"}}',
                ["read_file"],
            ),
        }
        for name, (raw, tools) in cases.items():
            with self.subTest(case=name):
                with self.assertRaises(JSONParserError):
                    parser.parse(raw, tools)

    # --- G5: PolicyEngine fail-closed untuk tool tanpa schema ---
    def test_g5_policy_fail_closed_tool_tanpa_schema(self):
        result = self.policy.evaluate("ghost_tool", {}, ["ghost_tool"])
        self.assertEqual(result.decision, PolicyDecision.DENY)

    def test_g5_tool_nyata_tidak_dieksekusi(self):
        """Tool handler (Mock) tidak boleh dipanggil untuk keputusan tak sah."""
        import tempfile
        from pathlib import Path

        from runtime.agent_runtime import AgentRuntime
        from runtime.tool_registry import ToolRegistry

        with tempfile.TemporaryDirectory() as tmp:
            handler = Mock(return_value="TIDAK BOLEH DIPANGGIL")
            registry = ToolRegistry()
            registry.register("read_file", handler)

            provider = Mock()
            provider.complete.return_value = Mock(
                content='{"tool":"delete_file","arguments":{}}',
                model="mock-model",
                finish_reason="stop",
                usage={},
            )
            runtime = AgentRuntime(
                registry=registry,
                audit_path=Path(tmp) / "audit.jsonl",
                llm_client=LLMClient(provider=provider, model="mock-model"),
            )
            loop = AgentLoop(runtime=runtime, max_iterations=2)

            result = loop.start("Uji tool tak terdaftar")

            self.assertEqual(result.status, "failed")
            handler.assert_not_called()
            self.assertEqual(runtime.tasks.list_tasks(), [])


if __name__ == '__main__':
    unittest.main()