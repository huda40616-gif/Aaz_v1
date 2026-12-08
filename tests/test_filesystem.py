import tempfile
import unittest
from pathlib import Path

from tools.filesystem import FileSystemTools, FileToolError


class FileSystemSafetyTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.tools = FileSystemTools(workspace=self.root)

    def test_write_api_is_disabled(self):
        target = self.root / "baru.txt"
        with self.assertRaises(FileToolError):
            self.tools.write_file(str(target), "isi baru")
        self.assertFalse(target.exists())

    def test_write_refuses_overwrite(self):
        target = self.root / "ada.txt"
        target.write_text("isi asli")

        with self.assertRaises(FileToolError):
            self.tools.write_file(str(target), "isi pengganti")

        self.assertEqual(target.read_text(), "isi asli")

    def test_edit_api_is_disabled_without_backup_or_change(self):
        target = self.root / "edit.txt"
        target.write_text("halo dunia")

        with self.assertRaises(FileToolError):
            self.tools.edit_file(str(target), "dunia", "Termux")
        self.assertEqual(target.read_text(), "halo dunia")

        backups = list(
            self.root.glob(".edit.txt.aaz-backup-*.bak")
        )
        self.assertEqual(backups, [])

    def test_directory_creation_api_is_disabled(self):
        target = self.root / "sub" / "folder"
        with self.assertRaises(FileToolError):
            self.tools.create_directory(str(target))
        self.assertFalse(target.exists())

    def test_no_match_does_not_create_backup(self):
        target = self.root / "tanpa-cocok.txt"
        target.write_text("teks awal")

        with self.assertRaises(FileToolError):
            self.tools.edit_file(str(target), "tidak ada", "pengganti")

        self.assertEqual(target.read_text(), "teks awal")
        self.assertEqual(
            list(self.root.glob(".tanpa-cocok.txt.aaz-backup-*.bak")),
            [],
        )

    def test_disabled_edit_preserves_content_and_permissions(self):
        target = self.root / "mode.txt"
        target.write_text("abc")
        target.chmod(0o640)

        with self.assertRaises(FileToolError):
            self.tools.edit_file(str(target), "abc", "xyz")

        self.assertEqual(target.read_text(), "abc")
        self.assertEqual(target.stat().st_mode & 0o777, 0o640)


if __name__ == "__main__":
    unittest.main()
