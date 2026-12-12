from pathlib import Path
import unittest
import xml.etree.ElementTree as ET


REPO_ROOT = Path(__file__).resolve().parent.parent


def resolve_android_root() -> Path:
    if (REPO_ROOT / "app" / "build.gradle.kts").is_file():
        return REPO_ROOT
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
            "app/src/main/res/xml/network_security_config.xml",
            "app/src/main/res/values/strings.xml",
            "app/src/main/cpp/CMakeLists.txt",
            "app/src/main/cpp/aaz_fast_hash.cpp",
            "app/src/main/java/org/agenticai/zero/MainActivity.kt",
            "app/src/main/java/org/agenticai/zero/GuidedBridgeAllInOne.kt",
            "app/src/main/java/org/agenticai/zero/AgenticStudioComponents.kt",
            "app/src/main/java/org/agenticai/zero/AgenticV2Panels.kt",
            "app/src/main/java/org/agenticai/zero/GuidedBridgeViewModel.kt",
            "app/src/main/java/org/agenticai/zero/AgenticOrchestrator.kt",
            "app/src/main/java/org/agenticai/zero/AiProvider.kt",
            "app/src/main/java/org/agenticai/zero/AazControlClient.kt",
            "app/src/main/java/org/agenticai/zero/AazWatchdogService.kt",
            "app/src/main/java/org/agenticai/zero/ApprovalRepository.kt",
            "app/src/main/java/org/agenticai/zero/HealthMonitor.kt",
            "app/src/main/java/org/agenticai/zero/SecretSecurity.kt",
            "app/src/main/java/org/agenticai/zero/GuidedBridgeIpc.kt",
            "app/src/main/java/org/agenticai/zero/StudioModels.kt",
            "app/src/main/java/org/agenticai/zero/DisplaySpecConfig.kt",
            "app/src/main/java/org/agenticai/zero/RuntimeGatewayAndAdapters.kt",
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
        self.assertIn("buildConfig = false", app_gradle)  # tidak ada secret tertanam APK

        manifest = (ANDROID_ROOT / "app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn("android.permission.INTERNET", manifest)
        self.assertNotIn("com.termux.permission.RUN_COMMAND", manifest)  # permission minimum
        self.assertIn('android:usesCleartextTraffic="false"', manifest)
        self.assertIn('android:networkSecurityConfig="@xml/network_security_config"', manifest)
        self.assertIn("AazWatchdogService", manifest)

        net_cfg = (ANDROID_ROOT / "app/src/main/res/xml/network_security_config.xml").read_text(
            encoding="utf-8"
        )
        self.assertIn('cleartextTrafficPermitted="false"', net_cfg)
        self.assertIn('cleartextTrafficPermitted="true"', net_cfg)
        self.assertIn("127.0.0.1", net_cfg)
        self.assertIn("localhost", net_cfg)

    def test_direct_inference_endpoint_and_model_configured(self) -> None:
        ai_provider = (
            ANDROID_ROOT / "app/src/main/java/org/agenticai/zero/AiProvider.kt"
        ).read_text(encoding="utf-8")
        self.assertIn("http://127.0.0.1:3001/v1/chat/completions", ai_provider)
        self.assertIn("http://127.0.0.1:8080/v1/chat/completions", ai_provider)
        self.assertIn('DEFAULT_MODEL = "auto"', ai_provider)
        self.assertIn("nvidia/nemotron-3.5-lightning:free", ai_provider)
        self.assertNotIn("BuildConfig.FREELLMAPI_API_KEY", ai_provider)

    def test_bak_files_isolated_from_active_app_and_gitignore_clean(self) -> None:
        settings_gradle = (ANDROID_ROOT / "settings.gradle.kts").read_text(encoding="utf-8")
        self.assertIn('include(":app")', settings_gradle)
        self.assertNotIn("android-app", settings_gradle)

        active_bak_files = [
            str(p.relative_to(ANDROID_ROOT))
            for p in (ANDROID_ROOT / "app" / "src").rglob("*.bak")
        ]
        self.assertEqual(
            active_bak_files,
            [],
            f"Ditemukan berkas .bak di modul aktif app/src/: {active_bak_files}",
        )

        gitignore_path = REPO_ROOT / ".gitignore"
        if gitignore_path.is_file():
            gitignore = gitignore_path.read_text(encoding="utf-8")
            for marker in ("<<<<<<<", "=======", ">>>>>>>"):
                self.assertNotIn(marker, gitignore)
            self.assertIn(".env", gitignore)
            self.assertIn("!.env.example", gitignore)
            self.assertIn("!apk-distribution/app-debug.apk", gitignore)

    def test_no_hardcoded_freellmapi_secret_in_android_sources(self) -> None:
        scan_roots = [
            ANDROID_ROOT / "app" / "src",
            ANDROID_ROOT / "app" / "build.gradle.kts",
            REPO_ROOT / "android-app" / "app" / "src",
            REPO_ROOT / "android-app" / "app" / "build.gradle.kts",
            REPO_ROOT / ".env.example",
        ]
        for target in scan_roots:
            if not target.exists():
                continue
            files = [target] if target.is_file() else [
                p for p in target.rglob("*")
                if p.is_file() and p.suffix in {".kt", ".java", ".kts", ".xml"}
            ]
            for src in files:
                text = src.read_text(encoding="utf-8", errors="ignore")
                self.assertNotRegex(
                    text,
                    r"freellmapi-[0-9a-f]{16,}",
                    f"Ditemukan token API hardcoded pada {src.relative_to(REPO_ROOT)}",
                )

    def test_launcher_activities_use_separate_tasks(self) -> None:
        # Regresi: dua ikon launcher dalam task yang sama membuat ikon
        # "Agentic AI studio" menampilkan layar token Device Control
        # (activity teratas task), bukan layar utama Studio.
        android_ns = "{http://schemas.android.com/apk/res/android}"
        manifest_path = ANDROID_ROOT / "app/src/main/AndroidManifest.xml"
        root = ET.parse(manifest_path).getroot()
        activities = {}
        for activity in root.iter("activity"):
            name = activity.get(f"{android_ns}name")
            actions = {
                action.get(f"{android_ns}name")
                for action in activity.iter("action")
            }
            categories = {
                category.get(f"{android_ns}name")
                for category in activity.iter("category")
            }
            activities[name] = (activity, actions, categories)

        for name in (".MainActivity", ".AazDeviceControlActivity"):
            self.assertIn(name, activities)
            activity, actions, categories = activities[name]
            self.assertIn("android.intent.action.MAIN", actions, name)
            self.assertIn("android.intent.category.LAUNCHER", categories, name)
            self.assertEqual(
                activity.get(f"{android_ns}launchMode"), "singleTask", name
            )

        main_affinity = activities[".MainActivity"][0].get(
            f"{android_ns}taskAffinity"
        )
        device_affinity = activities[".AazDeviceControlActivity"][0].get(
            f"{android_ns}taskAffinity"
        )
        self.assertEqual(device_affinity, "org.agenticai.zero.devicecontrol")
        self.assertNotEqual(main_affinity, device_affinity)

        device_control = (
            ANDROID_ROOT
            / "app/src/main/java/org/agenticai/zero/AazDeviceControlActivity.kt"
        ).read_text(encoding="utf-8")
        self.assertIn("Buka Agentic AI studio", device_control)
        self.assertIn("MainActivity::class.java", device_control)


    def test_freellm_setup_panel_and_friendly_503(self) -> None:
        # Regresi error 503 "No candidate model has a configured, usable
        # provider key": Owner harus melihat petunjuk setup yang jelas,
        # bukan "Respons Contoh" mentah, dan bisa membuka dashboard lokal.
        base = ANDROID_ROOT / "app/src/main/java/org/agenticai/zero"
        setup = (base / "FreeLlmSetup.kt").read_text(encoding="utf-8")
        self.assertIn('DASHBOARD_URL = "http://127.0.0.1:3001"', setup)
        self.assertIn('MODELS_URL = "http://127.0.0.1:3001/v1/models"', setup)
        self.assertIn("Buka Dashboard FreeLLMAPI", setup)
        self.assertIn("Cek Status AI", setup)
        self.assertIn("Providers atau API Keys", setup)
        self.assertIn("Jangan bagikan API key", setup)
        self.assertIn("isNoProviderKeyError", setup)
        self.assertIn("friendlyNoProviderKeyMessage", setup)
        self.assertIn("AI belum bisa menjawab", setup)
        # Tidak boleh ada key palsu / bypass: status hanya membaca /v1/models.
        self.assertIn('requestMethod = "GET"', setup)
        self.assertNotIn("Authorization", setup)

        ai_provider = (base / "AiProvider.kt").read_text(encoding="utf-8")
        self.assertIn("statusCode == 503", ai_provider)
        self.assertIn("FreeLlmSetup.isNoProviderKeyError", ai_provider)
        self.assertIn("FreeLlmSetup.friendlyNoProviderKeyMessage", ai_provider)
        self.assertNotIn("[Respons Contoh - Gagal", ai_provider)

        device = (base / "AazDeviceControlActivity.kt").read_text(encoding="utf-8")
        self.assertIn("Setup AI (FreeLLMAPI)", device)
        self.assertIn("Buka Dashboard FreeLLMAPI", device)
        self.assertIn("Cek Status AI", device)
        self.assertIn("FreeLlmSetup.checkStatusBlocking()", device)
        self.assertIn("Intent.ACTION_VIEW", device)

        panels = (base / "AgenticV2Panels.kt").read_text(encoding="utf-8")
        self.assertIn("fun FreeLlmSetupPanel", panels)
        self.assertIn("FreeLlmSetupPanel()", panels)
        self.assertIn("Buka Dashboard FreeLLMAPI", panels)
        self.assertIn("Cek Status AI", panels)
        self.assertIn("freellm_setup_panel", panels)

    def test_github_workflow_avoids_legacy_sdk_tools_and_deprecated_actions(self) -> None:
        wf_path = REPO_ROOT / ".github/workflows/build-android-apk.yml"
        if wf_path.is_file():
            wf = wf_path.read_text(encoding="utf-8")
            self.assertNotIn("android-actions/setup-android@v3", wf)
            self.assertEqual(wf.count("android-actions/setup-android"), 1)
            self.assertIn("android-actions/setup-android@v4", wf)
            self.assertIn("packages: ''", wf)
            self.assertNotIn("sdkmanager tools", wf)
            self.assertNotIn("sdkmanager --update", wf)
            self.assertNotIn("actions/upload-artifact@v3", wf)
            self.assertIn("actions/upload-artifact@v4", wf)
            self.assertIn("platform-tools", wf)
            self.assertIn("platforms;android-35", wf)
            self.assertIn("build-tools;36.0.0", wf)


if __name__ == "__main__":
    unittest.main()
