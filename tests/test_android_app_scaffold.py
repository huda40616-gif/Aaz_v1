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
        # Resolve from test file location: tests/ -> project root
        test_dir = Path(__file__).resolve().parent
        cls.project_root = test_dir.parent
        # Java files location in the android-app module
        cls.data_dir = cls.project_root / "android-app" / "app" / "src" / "main" / "java" / "org" / "agenticai" / "zero" / "data"

    def test_java_source_files_exist(self):
        """Required Java data source files must exist for Android build.
        
        This is the critical check that was failing in the GitHub
        Actions workflow: tests/test_android_app_scaffold.py was
        referenced but didn't exist, causing the 'Run Android
        scaffold checks' step to immediately fail.
        """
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


if __name__ == "__main__":
    unittest.main()
