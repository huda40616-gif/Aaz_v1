"""Pengujian keamanan Action JSON Parser."""

import unittest

from security.json_parser import (
    ActionJSONParser,
    JSONParserError,
)


class ActionJSONParserTests(unittest.TestCase):

    def setUp(self):
        self.parser = ActionJSONParser()
        self.tools = [
            "read_file",
            "list_directory",
            "write_file",
            "edit_file",
            "create_directory",
        ]

    def test_valid_read_action(self):
        result = self.parser.parse(
            '{"tool":"read_file","arguments":{"path":"/tmp/a.txt"}}',
            self.tools,
        )
        self.assertEqual(result.tool, "read_file")
        self.assertEqual(result.arguments, {"path": "/tmp/a.txt"})

    def test_valid_write_action_is_only_parsed(self):
        result = self.parser.parse(
            '{"tool":"write_file","arguments":'
            '{"path":"/tmp/a.txt","content":"Halo"}}',
            self.tools,
        )
        self.assertEqual(result.tool, "write_file")
        self.assertEqual(result.arguments["content"], "Halo")

    def test_empty_input_rejected(self):
        with self.assertRaises(JSONParserError):
            self.parser.parse("", self.tools)

    def test_invalid_json_rejected(self):
        with self.assertRaises(JSONParserError):
            self.parser.parse('{"tool":', self.tools)

    def test_markdown_fence_rejected(self):
        raw = '```json\n{"tool":"read_file","arguments":{}}\n```'
        with self.assertRaises(JSONParserError):
            self.parser.parse(raw, self.tools)

    def test_duplicate_top_level_key_rejected(self):
        raw = (
            '{"tool":"read_file",'
            '"tool":"write_file","arguments":{}}'
        )
        with self.assertRaises(JSONParserError):
            self.parser.parse(raw, self.tools)

    def test_duplicate_nested_key_rejected(self):
        raw = (
            '{"tool":"read_file","arguments":'
            '{"path":"/tmp/a","path":"/tmp/b"}}'
        )
        with self.assertRaises(JSONParserError):
            self.parser.parse(raw, self.tools)

    def test_extra_top_level_key_rejected(self):
        raw = (
            '{"tool":"read_file","arguments":{},'
            '"command":"unexpected"}'
        )
        with self.assertRaises(JSONParserError):
            self.parser.parse(raw, self.tools)

    def test_unknown_tool_rejected(self):
        raw = '{"tool":"delete_file","arguments":{"path":"/tmp/a"}}'
        with self.assertRaises(JSONParserError):
            self.parser.parse(raw, self.tools)

    def test_extra_argument_rejected(self):
        raw = (
            '{"tool":"read_file","arguments":'
            '{"path":"/tmp/a","command":"unexpected"}}'
        )
        with self.assertRaises(JSONParserError):
            self.parser.parse(raw, self.tools)

    def test_invalid_argument_type_rejected(self):
        raw = '{"tool":"read_file","arguments":{"path":123}}'
        with self.assertRaises(JSONParserError):
            self.parser.parse(raw, self.tools)

    def test_nan_rejected(self):
        raw = (
            '{"tool":"read_file","arguments":'
            '{"path":NaN}}'
        )
        with self.assertRaises(JSONParserError):
            self.parser.parse(raw, self.tools)

    def test_non_object_root_rejected(self):
        with self.assertRaises(JSONParserError):
            self.parser.parse('["read_file"]', self.tools)

    def test_input_over_size_limit_rejected(self):
        raw = " " * (self.parser.MAX_INPUT_SIZE + 1)
        with self.assertRaises(JSONParserError):
            self.parser.parse(raw, self.tools)


if __name__ == "__main__":
    unittest.main()
