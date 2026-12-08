"""Tes keamanan Researcher F11.4: allowlist, redaksi, batas, dan isolasi."""

import tempfile
import unittest
from pathlib import Path

from agents.researcher import (
    MAX_SOURCE_BYTES,
    ResearchError,
    Researcher,
)


TEST_TMP_ROOT = Path(__file__).resolve().parent.parent / "workspace" / "test-tmp"


class ResearcherSecurityTests(unittest.TestCase):

    def setUp(self):
        TEST_TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=TEST_TMP_ROOT)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "root"
        self.root.mkdir()
        self.outside = self.base / "outside"
        self.outside.mkdir()

    def write(self, relative, text, root=None):
        target = (root or self.root) / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    def test_allowlist_limits_scan_to_selected_subtree(self):
        self.write("publik/a.md", "Informasi publik tentang arsitektur.")
        self.write("privat/b.md", "Informasi privat tentang arsitektur.")

        researcher = Researcher(self.root, allowed_sources=["publik"])
        result = researcher.research("arsitektur")

        self.assertEqual(result.status, "PASS")
        sources = {finding.source for finding in result.findings}
        self.assertEqual(sources, {"publik/a.md"})

    def test_explicit_source_outside_allowlist_is_rejected(self):
        self.write("privat/b.md", "Informasi privat.")
        researcher = Researcher(self.root, allowed_sources=["publik"])

        result = researcher.research("privat", ["privat/b.md"])

        self.assertEqual(result.status, "FAIL")
        self.assertEqual(result.findings, [])

    def test_credential_content_is_skipped_and_not_quoted(self):
        self.write(
            "config.md",
            "Panduan konfigurasi.\nAPI_KEY=super-rahasia-1234567890\n",
        )
        self.write("aman.md", "Panduan konfigurasi aman.")

        researcher = Researcher(self.root)
        result = researcher.research("konfigurasi")

        serialized = " ".join(item.excerpt for item in result.findings)
        self.assertNotIn("super-rahasia", serialized)
        self.assertNotIn("API_KEY", serialized)
        self.assertIn("aman.md", {item.source for item in result.findings})

    def test_high_entropy_token_is_redacted_or_skipped(self):
        token = "AbCdEfGhIjKlMnOpQrStUvWxYz0123456789-_AbCd"
        self.write("catatan.md", f"Token internal: {token}\n")

        researcher = Researcher(self.root)
        result = researcher.research("token internal")

        serialized = " ".join(item.excerpt for item in result.findings)
        self.assertNotIn(token, serialized)

    def test_sensitive_name_patterns_are_denied(self):
        for name in (
            "credentials.json",
            "my-secret-plan.txt",
            "service.key",
            "id_rsa",
            ".env.local",
        ):
            self.write(name, "isi sensitif")

        researcher = Researcher(self.root)
        result = researcher.research("isi")

        self.assertEqual(result.findings, [])

    def test_sensitive_directory_is_not_scanned(self):
        self.write(".ssh/config", "Host rahasia")
        self.write("models/readme.md", "Model lokal")

        researcher = Researcher(self.root)
        result = researcher.research("model")

        sources = {item.source for item in result.findings}
        self.assertNotIn(".ssh/config", sources)
        self.assertNotIn("models/readme.md", sources)

    def test_symlink_escape_is_rejected(self):
        secret = self.outside / "luar.md"
        secret.write_text("data luar", encoding="utf-8")
        link = self.root / "keluar.md"
        try:
            link.symlink_to(secret)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink tidak tersedia.")

        researcher = Researcher(self.root)
        result = researcher.research("data", ["keluar.md"])

        self.assertEqual(result.findings, [])

    def test_source_size_limit_is_enforced(self):
        self.write("besar.md", "x" * (MAX_SOURCE_BYTES + 10))

        researcher = Researcher(self.root, max_source_bytes=1024)
        result = researcher.research("x")

        self.assertEqual(result.findings, [])

    def test_invalid_limits_are_rejected(self):
        with self.assertRaises(ValueError):
            Researcher(self.root, max_sources=0)
        with self.assertRaises(ValueError):
            Researcher(self.root, max_source_bytes=1)

    def test_question_with_secret_is_not_used_as_search_token(self):
        self.write("catatan.md", "Isi catatan biasa.")
        researcher = Researcher(self.root)

        result = researcher.research("api_key=abcdef123456")

        self.assertEqual(result.status, "PASS")
        self.assertTrue(result.findings)

    def test_no_write_or_shell_capability(self):
        researcher = Researcher(self.root)

        self.assertFalse(hasattr(researcher, "write_file"))
        self.assertFalse(hasattr(researcher, "run_shell"))
        self.assertFalse(hasattr(researcher, "execute"))


if __name__ == "__main__":
    unittest.main()
