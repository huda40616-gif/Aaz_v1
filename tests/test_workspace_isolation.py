"""Tes isolasi workspace dan penanganan symlink/TOCTOU F11."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.filesystem import FileSystemTools, FileToolError


TEST_TMP_ROOT = Path(__file__).resolve().parent.parent / "workspace" / "test-tmp"


class WorkspaceIsolationTests(unittest.TestCase):

    def setUp(self):
        TEST_TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=TEST_TMP_ROOT)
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
        written = self.tools.write_file("catatan.txt", "halo dunia")
        self.assertEqual(written, (self.root / "catatan.txt").resolve())
        self.assertEqual(self.tools.read_file("catatan.txt"), "halo dunia")

        self.tools.edit_file("catatan.txt", "dunia", "Termux")
        self.assertEqual(self.tools.read_file(str(self.root / "catatan.txt")),
                         "halo Termux")

        folder = self.tools.create_directory("sub/folder")
        self.assertTrue(folder.is_dir())
        names = [entry["name"] for entry in self.tools.list_directory(".")]
        self.assertIn("catatan.txt", names)

    def test_parent_traversal_is_rejected(self):
        (self.outside / "rahasia.txt").write_text("luar", encoding="utf-8")

        for operation in (
            lambda: self.tools.read_file("../outside/rahasia.txt"),
            lambda: self.tools.write_file("../outside/baru.txt", "x"),
            lambda: self.tools.create_directory("../outside/baru"),
            lambda: self.tools.list_directory("../outside"),
        ):
            with self.assertRaises(FileToolError):
                operation()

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
            self.tools.write_file("keluar/baru.txt", "x")

        with self.assertRaises(FileToolError):
            self.tools.read_file("keluar/apa.txt")

        with self.assertRaises(FileToolError):
            self.tools.create_directory("keluar/sub")

        self.assertFalse((self.outside / "baru.txt").exists())

    def test_special_characters_inside_workspace(self):
        name = "unik-ñ 文件 #1 (uji).txt"
        self.tools.write_file(name, "isi khusus")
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

    def test_toctou_change_is_detected_before_replace(self):
        target = self.root / "race.txt"
        target.write_text("isi asli", encoding="utf-8")

        original_write = self.tools._write_exclusive

        def racing_write(path, payload, mode=0o600, cancellation=None):
            result = original_write(
                path,
                payload,
                mode=mode,
                cancellation=cancellation,
            )
            if path.name.startswith(".race.txt.aaz-backup-"):
                target.write_text("diubah pihak lain", encoding="utf-8")
            return result

        with patch.object(self.tools, "_write_exclusive", side_effect=racing_write):
            with self.assertRaises(FileToolError):
                self.tools.edit_file("race.txt", "asli", "baru")

        self.assertEqual(target.read_text(encoding="utf-8"), "diubah pihak lain")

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
