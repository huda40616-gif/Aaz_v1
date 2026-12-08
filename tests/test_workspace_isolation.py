"""Tes isolasi workspace dan penanganan symlink/TOCTOU F11."""

import tempfile
import unittest
from pathlib import Path

from tools.filesystem import FileSystemTools, FileToolError


class WorkspaceIsolationTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.base = Path(self.temp.name)
        self.root = self.base / "root"
        self.root.mkdir()
        self.outside = self.base / "outside"
        self.outside.mkdir()
        self.tools = FileSystemTools(workspace=self.root)

    def make_symlink(self, target: Path, link: Path) -> None:
        try:
            link.symlink_to(target, target_is_directory=target.is_dir())
        except (OSError, NotImplementedError):
            self.skipTest("Symlink tidak tersedia pada filesystem ini.")

    def test_normal_paths_inside_workspace(self):
        (self.root / "catatan.txt").write_text(
            "halo dunia",
            encoding="utf-8",
        )
        self.assertEqual(self.tools.read_file("catatan.txt"), "halo dunia")

        for operation in (
            lambda: self.tools.write_file("baru.txt", "x"),
            lambda: self.tools.edit_file("catatan.txt", "dunia", "Termux"),
            lambda: self.tools.create_directory("sub/folder"),
        ):
            with self.assertRaises(FileToolError):
                operation()
        self.assertEqual(
            self.tools.read_file("catatan.txt"),
            "halo dunia",
        )
        self.assertFalse((self.root / "baru.txt").exists())
        self.assertFalse((self.root / "sub").exists())
        names = [entry["name"] for entry in self.tools.list_directory(".")]
        self.assertIn("catatan.txt", names)

    def test_parent_traversal_is_rejected(self):
        (self.outside / "rahasia.txt").write_text("luar", encoding="utf-8")

        for operation in (
            lambda: self.tools.read_file("../outside/rahasia.txt"),
            lambda: self.tools.list_directory("../outside"),
        ):
            with self.assertRaises(FileToolError):
                operation()

        with self.assertRaises(FileToolError):
            self.tools.write_file("../outside/baru.txt", "x")
        with self.assertRaises(FileToolError):
            self.tools.create_directory("../outside/baru")
        self.assertFalse((self.outside / "baru.txt").exists())

    def test_absolute_outside_path_is_rejected(self):
        (self.outside / "rahasia.txt").write_text("luar", encoding="utf-8")

        with self.assertRaises(FileToolError):
            self.tools.read_file(str(self.outside / "rahasia.txt"))

        with self.assertRaises(FileToolError):
            self.tools.write_file(str(self.outside / "baru.txt"), "x")

    def test_symlink_file_escape_is_rejected(self):
        secret = self.outside / "rahasia.txt"
        secret.write_text("isi di luar", encoding="utf-8")
        link = self.root / "link.txt"
        self.make_symlink(secret, link)

        with self.assertRaises(FileToolError):
            self.tools.read_file("link.txt")

        with self.assertRaises(FileToolError):
            self.tools.write_file("link.txt", "timpa")

        self.assertEqual(secret.read_text(encoding="utf-8"), "isi di luar")

    def test_nested_symlink_directory_escape_is_rejected(self):
        link = self.root / "keluar"
        self.make_symlink(self.outside, link)

        with self.assertRaises(FileToolError):
            self.tools.read_file("keluar/apa.txt")

        with self.assertRaises(FileToolError):
            self.tools.write_file("keluar/baru.txt", "x")
        with self.assertRaises(FileToolError):
            self.tools.create_directory("keluar/sub")

        self.assertFalse((self.outside / "baru.txt").exists())

    def test_special_characters_inside_workspace(self):
        name = "unik-ñ 文件 #1 (uji).txt"
        (self.root / name).write_text("isi khusus", encoding="utf-8")
        self.assertEqual(self.tools.read_file(name), "isi khusus")

    def test_missing_path_fails_safely(self):
        with self.assertRaises(FileToolError):
            self.tools.read_file("tidak-ada.txt")

        with self.assertRaises(FileToolError):
            self.tools.edit_file("tidak-ada.txt", "a", "b")

    def test_filename_with_directory_traversal_is_rejected(self):
        with self.assertRaises(FileToolError):
            self.tools.write_file("../evil.txt", "x")

        self.assertFalse((self.base / "evil.txt").exists())

    def test_edit_cannot_modify_existing_file(self):
        target = self.root / "race.txt"
        target.write_text("isi asli", encoding="utf-8")
        with self.assertRaises(FileToolError):
            self.tools.edit_file("race.txt", "asli", "baru")
        self.assertEqual(target.read_text(encoding="utf-8"), "isi asli")

    def test_sensitive_directory_is_not_traversable_via_symlink(self):
        secret_dir = self.base / ".ssh"
        secret_dir.mkdir()
        (secret_dir / "id_rsa").write_text("PRIVATE", encoding="utf-8")
        link = self.root / "ssh"
        self.make_symlink(secret_dir, link)

        with self.assertRaises(FileToolError):
            self.tools.list_directory("ssh")

        with self.assertRaises(FileToolError):
            self.tools.read_file("ssh/id_rsa")


if __name__ == "__main__":
    unittest.main()
