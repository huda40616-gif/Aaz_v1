import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.filesystem import FileSystemTools, FileToolError


class FileSystemSafetyTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.tools = FileSystemTools(workspace=self.root)

    def test_write_creates_new_file(self):
        target = self.root / "baru.txt"
        self.tools.write_file(str(target), "isi baru")
        self.assertEqual(target.read_text(), "isi baru")

    def test_write_refuses_overwrite(self):
        target = self.root / "ada.txt"
        target.write_text("isi asli")

        with self.assertRaises(FileToolError):
            self.tools.write_file(str(target), "isi pengganti")

        self.assertEqual(target.read_text(), "isi asli")

    def test_edit_creates_backup(self):
        target = self.root / "edit.txt"
        target.write_text("halo dunia")

        self.tools.edit_file(str(target), "dunia", "Termux")

        self.assertEqual(target.read_text(), "halo Termux")

        backups = list(
            self.root.glob(".edit.txt.aaz-backup-*.bak")
        )
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "halo dunia")

    def test_backup_failure_preserves_original(self):
        target = self.root / "gagal.txt"
        target.write_text("isi asli")

        with patch.object(
            FileSystemTools,
            "_write_exclusive",
            side_effect=OSError("simulasi backup gagal"),
        ):
            with self.assertRaises(FileToolError):
                self.tools.edit_file(str(target), "asli", "baru")

        self.assertEqual(target.read_text(), "isi asli")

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

    def test_edit_preserves_permissions(self):
        target = self.root / "mode.txt"
        target.write_text("abc")
        target.chmod(0o640)

        self.tools.edit_file(str(target), "abc", "xyz")

        self.assertEqual(target.stat().st_mode & 0o777, 0o640)


if __name__ == "__main__":
    unittest.main()
