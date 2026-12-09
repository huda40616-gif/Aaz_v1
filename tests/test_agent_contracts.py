"""Tes kontrak pesan antaragen F9."""

import json
import unittest

from agents.contracts import (
    AgentMessage,
    MAX_OUTPUT_BYTES,
    MessageContractError,
)


class AgentContractTests(unittest.TestCase):

    def make_message(self, **overrides):
        data = {
            "task_id": "task-1",
            "role": "planner",
            "input": {"goal_length": 10},
            "output": {"step_count": 2},
            "status": "completed",
            "evidence": [{"kind": "unit-test"}],
            "parent_task_id": None,
        }
        data.update(overrides)
        return AgentMessage.create(**data)

    def test_message_round_trip(self):
        message = self.make_message()

        restored = AgentMessage.from_json(message.to_json())

        self.assertEqual(restored.task_id, "task-1")
        self.assertEqual(restored.role, "planner")
        self.assertEqual(restored.output, {"step_count": 2})
        self.assertTrue(restored.agent_id.startswith("planner:"))

    def test_unknown_field_is_rejected(self):
        payload = self.make_message().to_dict()
        payload["unknown"] = "nilai"

        with self.assertRaises(MessageContractError):
            AgentMessage.from_json(json.dumps(payload))

    def test_duplicate_json_key_is_rejected(self):
        raw = (
            '{"task_id":"t","task_id":"t2","agent_id":"a",'
            '"role":"planner","input":{},"output":{},"status":"completed",'
            '"created_at":"2026-01-01T00:00:00+00:00",'
            '"updated_at":"2026-01-01T00:00:00+00:00",'
            '"error":null,"evidence":[],"parent_task_id":null}'
        )

        with self.assertRaises(MessageContractError):
            AgentMessage.from_json(raw)

    def test_secret_in_output_is_rejected(self):
        with self.assertRaises(MessageContractError):
            self.make_message(
                output={"value": "api_key=abcdef123456"},
            )

    def test_secret_in_input_is_rejected(self):
        with self.assertRaises(MessageContractError):
            self.make_message(
                input={"value": "Bearer abcdefghijklmnop"},
            )

    def test_oversized_output_is_rejected(self):
        with self.assertRaises(MessageContractError):
            self.make_message(output={"value": "A" * (MAX_OUTPUT_BYTES + 10)})

    def test_invalid_role_and_status_are_rejected(self):
        with self.assertRaises(MessageContractError):
            self.make_message(role="hacker")

        with self.assertRaises(MessageContractError):
            self.make_message(status="done")

    def test_invalid_timestamp_is_rejected(self):
        message = self.make_message()
        payload = message.to_dict()
        payload["created_at"] = "bukan-timestamp"

        with self.assertRaises(MessageContractError):
            AgentMessage.from_json(json.dumps(payload))

    def test_non_standard_json_constant_is_rejected(self):
        message = self.make_message()
        raw = message.to_json().replace(
            '"step_count":2',
            '"step_count":NaN',
        )

        with self.assertRaises(MessageContractError):
            AgentMessage.from_json(raw)


if __name__ == "__main__":
    unittest.main()
