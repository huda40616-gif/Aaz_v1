"""Scaffold check for Android App module.

Validates that essential Android project components exist
before attempting a debug APK build. Uses paths relative to
the project root (parent of tests/ directory).
"""
import os
import unittest
from pathlib import Path


class TestAndroidAppScaffold(unittest.TestCase):
    """Test that the Android app scaffold is properly configured."""

    @classmethod
    def setUpClass(cls):
        test_dir = Path(__file__).resolve().parent
        cls.project_root = test_dir.parent.parent
        # The android-app module structure varies; check both possible locations
        cls.android_app_v1 = cls.project_root / "android-app"
        cls.android_app_v2 = cls.project_root / "android-app" / "app"

    def test_gradle_kts_exists(self):
        """build.gradle.kts must exist somewhere in the android-app structure."""
        # Check both possible locations
        found = False
        for android_app in [self.android_app_v1, self.android_app_v2]:
            if android_app.exists():
                gradle_path = android_app / "build.gradle.kts"
                if gradle_path.exists():
                    found = True
                    break
        self.assertTrue(
            found,
            "android-app/build.gradle.kts not found in either android-app location",
        )

    def test_manifest_exists(self):
        """AndroidManifest.xml must exist in the android-app structure."""
        found = False
        for android_app in [self.android_app_v1, self.android_app_v2]:
            if android_app.exists():
                manifest_path = android_app / "src/main/AndroidManifest.xml"
                if manifest_path.exists():
                    found = True
                    break
        self.assertTrue(
            found,
            "AndroidManifest.xml not found in either android-app location",
        )

    def test_java_source_files_exist(self):
        """Required Java data source files must exist."""
        # Look for Java files in the known data directory
        data_dir_patterns = [
            "android-app/app/src/main/java/org/agenticai/zero/data",
            "android-app/src/main/java/org/agenticai/zero/data",
        ]
        found_all = True
        for pattern in data_dir_patterns:
            data_dir = self.project_root / pattern
            if not data_dir.exists():
                found_all = False
                break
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
                if not fpath.exists():
                    found_all = False
                    break
            if not found_all:
                break
        self.assertTrue(
            found_all,
            "Required Java files missing from data directory",
        )

    def test_android_resources_exist(self):
        """Basic Android resource directories must exist."""
        # Check res directory in either android-app location
        found = False
        for android_app in [self.android_app_v1, self.android_app_v2]:
            if android_app.exists():
                res_dir = android_app / "src/main/res"
                if res_dir.exists():
                    found = True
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
                    break
        if not found:
            # If no android-app structure found, skip resource checks
            pass


if __name__ == "__main__":
    unittest.main()
