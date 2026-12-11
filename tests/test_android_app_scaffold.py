"""Scaffold check for Android App module.

Validates that the essential Android project structure and required
Java source files exist before attempting a debug APK build.
"""
import os
import unittest
from pathlib import Path


class TestAndroidAppScaffold(unittest.TestCase):
    """Test that the Android app scaffold is properly configured."""

    def test_gradle_kts_exists(self):
        """build.gradle.kts must exist at the android-app root."""
        # Resolve path relative to test file location
        test_dir = Path(__file__).resolve().parent
        android_app = test_dir.parent.parent / "android-app"
        gradle_path = android_app / "build.gradle.kts"
        self.assertTrue(
            gradle_path.exists(),
            f"android-app/build.gradle.kts not found at {gradle_path}",
        )

    def test_manifest_exists(self):
        """AndroidManifest.xml must exist."""
        test_dir = Path(__file__).resolve().parent
        android_app = test_dir.parent.parent / "android-app"
        manifest_path = android_app / "src/main/AndroidManifest.xml"
        self.assertTrue(
            manifest_path.exists(),
            f"AndroidManifest.xml not found at {manifest_path}",
        )

    def test_java_source_files_exist(self):
        """Required Java data source files must exist."""
        test_dir = Path(__file__).resolve().parent
        android_app = test_dir.parent.parent / "android-app"
        data_dir = android_app / "src/main/java/org/agenticai/zero/data"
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
        test_dir = Path(__file__).resolve().parent
        android_app = test_dir.parent.parent / "android-app"
        res_dir = android_app / "src/main/res"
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
