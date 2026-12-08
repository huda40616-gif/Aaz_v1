"""Pengujian keamanan DecisionParser."""

import unittest

from security.decision_parser import DecisionParser
from security.json_parser import JSONParserError


TOOLS = [
    "read_file",
    "write_file",
    "edit_file",
    "create_directory",
    "list_directory",
]


class DecisionParserTests(unittest.TestCase):

    def setUp(self):
        self.parser = DecisionParser()

    def test_valid_tool_call(self):
        result = self.parser.parse(
            '{"tool":"read_file","arguments":{"path":"README.md"}}',
            TOOLS,
        )
        self.assertEqual(result.kind, "tool")
        self.assertEqual(result.tool, "read_file")

    def test_valid_final_answer(self):
        result = self.parser.parse(
            '{"final":"Tugas selesai."}',
            TOOLS,
        )
        self.assertEqual(result.kind, "final")
        self.assertEqual(result.content, "Tugas selesai.")

    def test_write_tool_is_only_parsed(self):
        result = self.parser.parse(
            '{"tool":"write_file","arguments":'
            '{"path":"test.txt","content":"hello"}}',
            TOOLS,
        )
        self.assertEqual(result.kind, "tool")

    def test_empty_response_rejected(self):
        with self.assertRaises(JSONParserError):
            self.parser.parse("", TOOLS)

    def test_invalid_json_rejected(self):
        with self.assertRaises(JSONParserError):
            self.parser.parse("{invalid}", TOOLS)

    def test_markdown_fence_rejected(self):
        with self.assertRaises(JSONParserError):
            self.parser.parse(
                '```json\n{"final":"OK"}\n```',
                TOOLS,
            )

    def test_duplicate_key_rejected(self):
        with self.assertRaises(JSONParserError):
            self.parser.parse(
                '{"final":"A","final":"B"}',
                TOOLS,
            )

    def test_unknown_tool_rejected(self):
        with self.assertRaises(JSONParserError):
            self.parser.parse(
                '{"tool":"delete_file","arguments":{"path":"x"}}',
                TOOLS,
            )

    def test_extra_root_key_rejected(self):
        with self.assertRaises(JSONParserError):
            self.parser.parse(
                '{"final":"OK","extra":true}',
                TOOLS,
            )

    def test_empty_final_rejected(self):
        with self.assertRaises(JSONParserError):
            self.parser.parse('{"final":"  "}', TOOLS)

    def test_invalid_arguments_rejected(self):
        with self.assertRaises(JSONParserError):
            self.parser.parse(
                '{"tool":"read_file","arguments":{"path":123}}',
                TOOLS,
            )

    def test_oversized_response_rejected(self):
        raw = '{"final":"' + ("A" * 70000) + '"}'
        with self.assertRaises(JSONParserError):
            self.parser.parse(raw, TOOLS)

    def test_multiple_decisions_rejected(self):
        with self.assertRaises(JSONParserError):
            self.parser.parse(
                '{"tool":"read_file","arguments":'
                '{"path":"README.md"},"final":"Selesai"}',
                TOOLS,
            )


if __name__ == "__main__":
    unittest.main()
