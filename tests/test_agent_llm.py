"""Pengujian koneksi LLM dengan AgentRuntime."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from runtime.agent_runtime import AgentRuntime
from runtime.llm_client import LLMClient


class AgentLLMTests(unittest.TestCase):

    def test_agent_runtime_can_ask_llm(self):
        fake_provider = Mock()
        fake_provider.complete.return_value = Mock(
            content="Jawaban dari AI",
            model="mock-model",
            finish_reason="stop",
            usage={"total_tokens": 10},
        )

        client = LLMClient(
            provider=fake_provider,
            model="mock-model",
        )

        with tempfile.TemporaryDirectory() as directory:
            runtime = AgentRuntime(
                llm_client=client,
                audit_path=Path(directory) / "audit.jsonl",
            )

            response = runtime.ask(
                messages=[
                    {"role": "user", "content": "Halo AI"}
                ],
                max_tokens=64,
            )

            self.assertEqual(response.content, "Jawaban dari AI")

            events = runtime.audit.read_events()
            self.assertTrue(
                any(
                    event.get("event") == "llm_request_completed"
                    for event in events
                )
            )

        fake_provider.complete.assert_called_once()


if __name__ == "__main__":
    unittest.main()
