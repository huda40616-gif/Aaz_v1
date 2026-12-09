import unittest

from security.policy import PolicyEngine, PolicyDecision


class PolicyEngineTests(unittest.TestCase):
    def setUp(self):
        self.policy = PolicyEngine()
        self.tools = [
            "read_file",
            "list_directory",
            "write_file",
            "edit_file",
            "create_directory",
        ]

    def check(self, tool, arguments):
        return self.policy.evaluate(tool, arguments, self.tools)

    def test_read_allowed(self):
        result = self.check("read_file", {"path": "/tmp/a.txt"})
        self.assertEqual(result.decision, PolicyDecision.ALLOW)

    def test_list_allowed(self):
        result = self.check("list_directory", {})
        self.assertEqual(result.decision, PolicyDecision.ALLOW)

    def test_write_requires_approval(self):
        result = self.check(
            "write_file",
            {"path": "/tmp/a.txt", "content": "Halo"},
        )
        self.assertEqual(result.decision, PolicyDecision.REQUIRE_APPROVAL)

    def test_write_empty_content_denied(self):
        result = self.check(
            "write_file",
            {"path": "/tmp/a.txt", "content": ""},
        )
        self.assertEqual(result.decision, PolicyDecision.DENY)

    def test_write_whitespace_content_denied(self):
        result = self.check(
            "write_file",
            {"path": "/tmp/a.txt", "content": " \t\n"},
        )
        self.assertEqual(result.decision, PolicyDecision.DENY)

    def test_edit_requires_approval(self):
        result = self.check(
            "edit_file",
            {"path": "/tmp/a.txt", "old_text": "lama", "new_text": "baru"},
        )
        self.assertEqual(result.decision, PolicyDecision.REQUIRE_APPROVAL)

    def test_edit_empty_new_text_still_requires_approval(self):
        result = self.check(
            "edit_file",
            {"path": "/tmp/a.txt", "old_text": "lama", "new_text": ""},
        )
        self.assertEqual(result.decision, PolicyDecision.REQUIRE_APPROVAL)

    def test_directory_requires_approval(self):
        result = self.check("create_directory", {"path": "/tmp/folder"})
        self.assertEqual(result.decision, PolicyDecision.REQUIRE_APPROVAL)

    def test_unknown_tool_denied(self):
        result = self.check("delete_file", {"path": "/tmp/a.txt"})
        self.assertEqual(result.decision, PolicyDecision.DENY)

    def test_unregistered_tool_denied(self):
        result = self.policy.evaluate("read_file", {"path": "/tmp/a"}, [])
        self.assertEqual(result.decision, PolicyDecision.DENY)

    def test_missing_argument_denied(self):
        result = self.check("write_file", {"path": "/tmp/a.txt"})
        self.assertEqual(result.decision, PolicyDecision.DENY)

    def test_extra_argument_denied(self):
        result = self.check(
            "read_file",
            {"path": "/tmp/a.txt", "command": "rm -rf"},
        )
        self.assertEqual(result.decision, PolicyDecision.DENY)

    def test_empty_path_denied(self):
        result = self.check("read_file", {"path": ""})
        self.assertEqual(result.decision, PolicyDecision.DENY)

    def test_invalid_type_denied(self):
        result = self.check("read_file", {"path": 123})
        self.assertEqual(result.decision, PolicyDecision.DENY)

    def test_edit_replace_all_true_allowed(self):
        result = self.check(
            "edit_file",
            {
                "path": "/tmp/a.txt",
                "old_text": "lama",
                "new_text": "baru",
                "replace_all": True,
            },
        )
        self.assertEqual(
            result.decision,
            PolicyDecision.REQUIRE_APPROVAL,
        )

    def test_edit_replace_all_invalid_type_denied(self):
        result = self.check(
            "edit_file",
            {
                "path": "/tmp/a.txt",
                "old_text": "lama",
                "new_text": "baru",
                "replace_all": "yes",
            },
        )
        self.assertEqual(result.decision, PolicyDecision.DENY)

    def test_empty_old_text_denied(self):
        result = self.check(
            "edit_file",
            {"path": "/tmp/a.txt", "old_text": "", "new_text": "baru"},
        )
        self.assertEqual(result.decision, PolicyDecision.DENY)


if __name__ == "__main__":
    unittest.main()
