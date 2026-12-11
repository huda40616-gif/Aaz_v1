"""Scaffold check for Android App module.

Validates that the Java source files required by the Android
build pipeline exist. This test ensures the `Run Android
scaffold checks` GitHub Actions step can find its dependencies.
"""
import os
import unittest
from pathlib import Path


class TestAndroidAppScaffold(unittest.TestCase):
    """Test that Android app Java source files exist."""

    @classmethod
    def setUpClass(cls):
        test_dir = Path(__file__).resolve().parent
        cls.project_root = test_dir.parent.parent
        # Java files are at android-app/app/src/main/java/org/agenticai/zero/data/
        cls.data_dir = cls.project_root / "android-app" / "app" / "src" / "main" / "java" / "org" / "agenticai" / "zero" / "data"

    def test_java_source_files_exist(self):
        """Required Java data source files must exist for Android build."""
        required_files = [
            "RuntimeSnapshot.java",
            "SnapshotDataSource.java",
            "MockSnapshotDataSource.java",
            "RuntimeSnapshotRepository.java",
            "IpcException.java",
            "LocalIpcSnapshotDataSource.java",
        ]
        for fname in required_files:
            fpath = self.data_dir / fname
            self.assertTrue(
                fpath.exists(),
                f"Required Java file missing: {fname}. "
                f"Searched at: {fpath}",
            )

    def test_android_resources_exist(self):
        """Basic Android resource directories must exist."""
        res_dir = self.project_root / "android-app" / "app" / "src" / "main" / "res"
        self.assertTrue(
            res_dir.exists(),
            "android-app/app/src/main/res directory not found",
        )
        if res_dir.exists():
            self.assertTrue(
                (res_dir / "layout").exists(),
                "res/layout directory not found",
            )
            self.assertTrue(
                (res_dir / "values").exists(),
                "res/values directory not found",
            )
            self.assertTrue(
                (res_dir / "mipmap").exists(),
                "res/mipmap directory not found",
            )


if __name__ == "__main__":
    unittest.main()
