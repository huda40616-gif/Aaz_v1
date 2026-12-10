#!/usr/bin/env python3
"""Pengujian otomatis untuk studio_backend.py (mode zero, multi, fallback, pembatalan, galat)."""

import json
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio_backend as sb


def default_agents():
    return [
        sb.AgentProfile("builtin-perencana", "Perencana", "Memecah tujuan", True),
        sb.AgentProfile("builtin-peneliti", "Peneliti", "Mengumpulkan fakta", True),
        sb.AgentProfile("builtin-penulis", "Penulis", "Menyusun draf", True),
        sb.AgentProfile("builtin-pengkritik", "Pengkritik", "Mengkritik hasil", False),
    ]


class StudioBackendTests(unittest.TestCase):

    def test_parse_plan_steps_strips_fences_filters_inactive_and_limits_5(self):
        agents = default_agents()
        raw = """Berikut rencananya:
```json
{
  "steps": [
    {"agent": "peneliti", "task": "Cari data"},
    {"agent": "Pengkritik", "task": "Harus dibuang karena nonaktif"},
    {"agent": "Hantu", "task": "Harus dibuang karena tidak ada"},
    {"agent": "Penulis", "task": "Tulis draf 1"},
    {"agent": "Penulis", "task": "Tulis draf 2"},
    {"agent": "Peneliti", "task": "Verifikasi 3"},
    {"agent": "Penulis", "task": "Final 4"},
    {"agent": "Penulis", "task": "Ekstra 6 yang harus terpotong"}
  ]
}
```
Terima kasih."""
        steps = sb.parse_plan_steps(raw, agents)
        self.assertEqual(len(steps), 5)
        self.assertEqual([s.agent.name for s in steps], ["Peneliti", "Penulis", "Penulis", "Peneliti", "Penulis"])

    def test_multi_agent_invalid_plan_falls_back_to_first_active_agent(self):
        agents = default_agents()
        fake_client = mock.MagicMock(spec=sb.ModelServiceClient)
        fake_client.call_model.side_effect = [
            "bukan json sama sekali",
            "Hasil fallback lengkap",
        ]
        orch = sb.AgenticOrchestrator(fake_client)
        events = []
        orch.execute("run-1", "multi", "Buat ringkasan", agents, events.append)

        event_types = [e["event"] for e in events]
        self.assertIn("done", event_types)
        fallback_logs = [
            e for e in events
            if e["event"] == "log" and "Rencana JSON tidak valid atau kosong" in e["message"]
        ]
        self.assertEqual(len(fallback_logs), 1)
        chips = [e for e in events if e["event"] == "step_chip"]
        self.assertEqual(len(chips), 1)
        self.assertEqual(chips[0]["agent"], "Perencana")
        self.assertEqual(chips[0]["output"], "Hasil fallback lengkap")

    def test_zero_agent_streams_and_completes(self):
        fake_client = mock.MagicMock(spec=sb.ModelServiceClient)

        def _fake_call(prompt, cancel_event, on_text=None):
            if on_text:
                on_text("Bagian 1")
                on_text("Bagian 1 dan 2")
            return "Bagian 1 dan 2"

        fake_client.call_model.side_effect = _fake_call
        orch = sb.AgenticOrchestrator(fake_client)
        events = []
        orch.execute("run-z", "zero", "Jelaskan gravitasi", [], events.append)

        chunks = [e["text"] for e in events if e["event"] == "result_chunk"]
        self.assertEqual(chunks, ["Bagian 1", "Bagian 1 dan 2"])
        self.assertEqual(events[-1]["event"], "done")

    def test_error_mapping_and_cancellation(self):
        self.assertEqual(
            sb.translate_error_to_indonesian(sb.StudioExecutionError("not_granted", "Izin belum diberikan untuk mengakses layanan AI.")),
            ("not_granted", "Izin belum diberikan untuk mengakses layanan AI."),
        )
        self.assertEqual(
            sb.translate_error_to_indonesian(RuntimeError("rate_limited: 429")),
            ("rate_limited", "Terlalu banyak permintaan. Silakan coba beberapa saat lagi."),
        )

        fake_client = mock.MagicMock(spec=sb.ModelServiceClient)

        def _abort_call(prompt, cancel_event, on_text=None):
            cancel_event.set()
            raise sb.StudioExecutionError("aborted", "Dihentikan oleh pengguna.")

        fake_client.call_model.side_effect = _abort_call
        orch = sb.AgenticOrchestrator(fake_client)
        events = []
        orch.execute("run-c", "zero", "Uji batal", [], events.append)
        self.assertEqual(events[-1]["event"], "aborted")
        self.assertEqual(events[-1]["message"], "Dihentikan oleh pengguna")


if __name__ == "__main__":
    unittest.main()
