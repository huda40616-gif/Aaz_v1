"""Scaffold check for Android App module.

Validates that the essential Android project structure and required
Java source files exist before attempting a debug APK build.
"""
import os
import unittest
from pathlib import Path


class TestAndroidAppScaffold(unittest.TestCase):
    """Test that the Android app scaffold is properly configured."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
        cls.android_app = cls.project_root / "android-app"
        cls_gradle = cls.android_app / "build.gradle.kts"
        cls_manifest = cls.android_app / "src/main/AndroidManifest.xml"

    def test_gradle_kts_exists(self):
        """build.gradle.kts must exist at the android-app root."""
        self.assertTrue(
            self.android_app.joinpath("build.gradle.kts").exists(),
            "android-app/build.gradle.kts not found",
        )

    def test_manifest_exists(self):
        """AndroidManifest.xml must exist."""
        self.assertTrue(
            self.android_app.joinpath("src/main/AndroidManifest.xml").exists(),
            "AndroidManifest.xml not found",
        )

    def test_java_source_files_exist(self):
        """Required Java data source files must exist."""
        data_dir = (
            self.android_app
            / "src/main/java/org/agenticai/zero/data"
        )
        required_files = [
            "RuntimeSnapshot.java",
            "SnapshotDataSource.java",
            "MockSnapshotDataSource.java",
            "RuntimeSnapshotRepository.java",
            "IpcException.java",
            "LocalIpcSnapshotDataSource.java",
        ]
        for fname in required_files:
            fpath = data_dir / fname
            self.assertTrue(
                fpath.exists(),
                f"Required Java file missing: {fname}",
            )

    def test_android_resources_exist(self):
        """Basic Android resource files must exist."""
        res_dir = self.android_app / "src/main/res"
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
