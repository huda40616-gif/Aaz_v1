"""Tes path guard terbatas untuk Researcher."""

import tempfile
import unittest
from pathlib import Path

from security.path_guard import PathGuardError, resolve_within


class RestrictedPathGuardTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "root"
        self.root.mkdir()
        (self.root / "safe.txt").write_text("data", encoding="utf-8")
        (Path(self.temp.name) / "outside.txt").write_text(
            "rahasia",
            encoding="utf-8",
        )

    def test_relative_path_inside_root_is_allowed(self):
        resolved = resolve_within(self.root, "safe.txt", must_exist=True)
        self.assertEqual(resolved, (self.root / "safe.txt").resolve())

    def test_parent_traversal_is_rejected(self):
        with self.assertRaises(PathGuardError):
            resolve_within(self.root, "../outside.txt", must_exist=True)

    def test_absolute_outside_path_is_rejected(self):
        with self.assertRaises(PathGuardError):
            resolve_within(
                self.root,
                str(Path(self.temp.name) / "outside.txt"),
                must_exist=True,
            )

    def test_symlink_escape_is_rejected(self):
        link = self.root / "link.txt"
        try:
            link.symlink_to(Path(self.temp.name) / "outside.txt")
        except (OSError, NotImplementedError):
            self.skipTest("Symlink tidak tersedia pada filesystem ini.")

        with self.assertRaises(PathGuardError):
            resolve_within(self.root, "link.txt", must_exist=True)


if __name__ == "__main__":
    unittest.main()
