"""Static checks for the project-local OpenCode v2 role boundary."""

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ROLE_IDS = {
    "orchestrator",
    "planner",
    "build",
    "explore",
    "reviewer",
    "verifier",
}
FORBIDDEN_TOOLS = {
    "edit",
    "shell",
    "external_directory",
    "webfetch",
    "websearch",
    "execute",
    "skill",
}


def _effective(rules, action, resource):
    """Return the last matching exact/wildcard rule for a test resource."""
    result = "ask"
    for rule in rules:
        if rule["action"] not in ("*", action):
            continue
        pattern = rule["resource"]
        if pattern == "*" or pattern == resource:
            result = rule["effect"]
    return result


class ProjectOpenCodeConfigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads((ROOT / "opencode.json").read_text())

    def test_v2_config_uses_local_provider_only(self):
        self.assertIn("providers", self.config)
        self.assertNotIn("provider", self.config)
        self.assertEqual(self.config["default_agent"], "orchestrator")
        self.assertEqual(set(self.config["providers"]), {"llama_cpp"})
        provider = self.config["providers"]["llama_cpp"]
        self.assertEqual(
            provider["settings"]["baseURL"], "http://127.0.0.1:8080/v1"
        )
        self.assertNotIn("apiKey", provider["settings"])
        self.assertEqual(
            self.config["model"],
            "llama_cpp/qwen2.5-0.5b-instruct-q4_0",
        )

    def test_exactly_six_callable_project_profiles(self):
        agents_dir = ROOT / ".opencode" / "agents"
        profiles = {
            path.stem
            for path in agents_dir.glob("*.md")
            if path.is_file()
        }
        self.assertEqual(profiles, ROLE_IDS)
        self.assertEqual(
            {name for name, cfg in self.config["agents"].items()
             if cfg.get("mode") in {"primary", "subagent", "all"}},
            ROLE_IDS,
        )
        self.assertNotIn("executor", self.config["agents"])

    def test_mutation_and_external_access_denied_for_every_role(self):
        for role in ROLE_IDS:
            with self.subTest(role=role):
                rules = self.config["agents"][role]["permissions"]
                for action in FORBIDDEN_TOOLS:
                    self.assertEqual(
                        _effective(rules, action, "sample"),
                        "deny",
                        f"{role} must deny {action}",
                    )
                self.assertEqual(_effective(rules, "edit", "sample"), "deny")
                self.assertEqual(_effective(rules, "shell", "sample"), "deny")
                self.assertEqual(_effective(rules, "grep", "secret"), "deny")
                self.assertEqual(_effective(rules, "read", ".env"), "deny")
                self.assertEqual(_effective(rules, "read", ".env.local"), "deny")

    def test_no_role_can_read_env_files_via_global_rules(self):
        for ruleset in [
            self.config["permissions"],
            *(agent["permissions"] for agent in self.config["agents"].values()
              if "permissions" in agent),
        ]:
            self.assertEqual(_effective(ruleset, "read", ".env"), "deny")
            self.assertEqual(
                _effective(ruleset, "read", ".env.local"), "deny"
            )

    def test_nested_backup_profiles_are_disabled(self):
        for path in (ROOT / ".opencode" / "agents").glob("*/*.md"):
            relative_id = str(path.relative_to(ROOT / ".opencode" / "agents"))
            agent_id = relative_id[:-3].replace("\\", "/")
            self.assertTrue(
                self.config["agents"].get(agent_id, {}).get("disabled"),
                f"nested backup profile {agent_id} must be disabled",
            )

    def test_profile_frontmatter_matches_role_names(self):
        expected = {
            "orchestrator": "primary",
            "planner": "subagent",
            "build": "subagent",
            "explore": "subagent",
            "reviewer": "subagent",
            "verifier": "subagent",
        }
        for name, mode in expected.items():
            text = (ROOT / ".opencode" / "agents" / f"{name}.md").read_text()
            match = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
            self.assertIsNotNone(match, name)
            frontmatter = match.group(1)
            self.assertIn(f"mode: {mode}", frontmatter)
            self.assertNotRegex(frontmatter, r"(?m)^temperature:")


if __name__ == "__main__":
    unittest.main()
