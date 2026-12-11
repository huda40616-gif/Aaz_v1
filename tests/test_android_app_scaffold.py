from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parent.parent


def resolve_android_root() -> Path:
    nested = REPO_ROOT / "android-app"
    if (nested / "app" / "build.gradle.kts").is_file():
        return nested
    return REPO_ROOT


ANDROID_ROOT = resolve_android_root()


class AndroidAppScaffoldTest(unittest.TestCase):
    def test_required_gradle_and_android_files_exist(self) -> None:
        required_files = [
            "build.gradle.kts",
            "settings.gradle.kts",
            "gradle.properties",
            "gradle/libs.versions.toml",
            "gradle/wrapper/gradle-wrapper.properties",
            "app/build.gradle.kts",
            "app/src/main/AndroidManifest.xml",
            "app/src/main/res/values/strings.xml",
            "app/src/main/java/org/agenticai/zero/MainActivity.kt",
            "app/src/main/java/org/agenticai/zero/GuidedBridgeAllInOne.kt",
            "app/src/main/java/org/agenticai/zero/AgenticStudioComponents.kt",
            "app/src/main/java/org/agenticai/zero/GuidedBridgeViewModel.kt",
            "app/src/main/java/org/agenticai/zero/AgenticOrchestrator.kt",
            "app/src/main/java/org/agenticai/zero/AiProvider.kt",
            "app/src/main/java/org/agenticai/zero/GuidedBridgeIpc.kt",
            "app/src/main/java/org/agenticai/zero/StudioModels.kt",
            "app/src/main/java/org/agenticai/zero/DisplaySpecConfig.kt",
        ]
        missing = [rel for rel in required_files if not (ANDROID_ROOT / rel).is_file()]
        self.assertEqual(
            missing,
            [],
            f"Berkas proyek Android tidak lengkap di {ANDROID_ROOT}: {missing}",
        )

    def test_manifest_and_gradle_config_are_consistent(self) -> None:
        app_gradle = (ANDROID_ROOT / "app/build.gradle.kts").read_text(encoding="utf-8")
        self.assertIn('applicationId = "org.agenticai.zero"', app_gradle)
        self.assertIn("compileSdk = 35", app_gradle)
        self.assertIn("minSdk = 26", app_gradle)
        self.assertIn("targetSdk = 35", app_gradle)
        self.assertIn("compose = true", app_gradle)
        self.assertIn("buildConfig = true", app_gradle)

        manifest = (ANDROID_ROOT / "app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn("android.permission.INTERNET", manifest)
        self.assertIn('android:usesCleartextTraffic="true"', manifest)

    def test_direct_inference_endpoint_and_model_configured(self) -> None:
        ai_provider = (
            ANDROID_ROOT / "app/src/main/java/org/agenticai/zero/AiProvider.kt"
        ).read_text(encoding="utf-8")
        self.assertIn("http://127.0.0.1:3001/v1/chat/completions", ai_provider)
        self.assertIn("nvidia/nemotron-3.5-lightning:free", ai_provider)
        self.assertIn("BuildConfig.FREELLMAPI_API_KEY", ai_provider)


if __name__ == "__main__":
    unittest.main()
