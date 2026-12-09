"""Static completeness and security checks for the native AAZ Android app."""

import json
import re
import subprocess
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "android-app"
MAIN = APP / "app" / "src" / "main"
MANIFEST = MAIN / "AndroidManifest.xml"
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"
SNAPSHOT_SCHEMA = {
    "version",
    "timestamp",
    "runtime_state",
    "active_tasks",
    "health_metrics",
    "error_state",
}


class AndroidAppScaffoldTests(unittest.TestCase):
    def test_required_gradle_and_android_files_exist(self):
        required = (
            APP / "settings.gradle.kts",
            APP / "build.gradle.kts",
            APP / "gradle.properties",
            APP / "gradle" / "wrapper" / "gradle-wrapper.properties",
            APP / "app" / "build.gradle.kts",
            MANIFEST,
            MAIN / "res" / "values" / "strings.xml",
            MAIN / "res" / "values" / "colors.xml",
            MAIN / "res" / "values" / "themes.xml",
            MAIN / "res" / "drawable" / "ic_launcher_background.xml",
            MAIN / "res" / "drawable" / "ic_launcher_foreground.xml",
            MAIN / "res" / "mipmap-anydpi-v26" / "ic_launcher.xml",
            MAIN / "java" / "org" / "agenticai" / "zero" / "MainActivity.java",
            MAIN / "java" / "org" / "agenticai" / "zero" / "data"
            / "RuntimeSnapshot.java",
            MAIN / "java" / "org" / "agenticai" / "zero" / "data"
            / "SnapshotDataSource.java",
            MAIN / "java" / "org" / "agenticai" / "zero" / "data"
            / "MockSnapshotDataSource.java",
            MAIN / "java" / "org" / "agenticai" / "zero" / "data"
            / "LocalIpcSnapshotDataSource.java",
            MAIN / "java" / "org" / "agenticai" / "zero" / "data"
            / "RuntimeSnapshotRepository.java",
            ROOT / "runtime" / "android_snapshot_ipc.py",
            ROOT / "tests" / "test_android_snapshot_ipc.py",
            ROOT / "tests" / "test_android_ipc_cli.py",
            ROOT / "scripts" / "build_android_termux.sh",
            ROOT / "docs" / "android-runtime-ipc.md",
            ROOT / "docs" / "examples" / "android-runtime-snapshot-v1.json",
            ROOT / ".github" / "workflows" / "build-android-apk.yml",
        )
        for path in required:
            with self.subTest(path=path.relative_to(ROOT)):
                self.assertTrue(path.is_file())

    def test_gitignore_excludes_local_android_and_runtime_artifacts(self):
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        for pattern in (
            ".env",
            "*.key",
            "**/.gradle/",
            "android-app/local.properties",
            "*.apk",
            "*.aab",
            "router/routing_decisions.jsonl",
            "outputs/f11-local-inference-raw.json",
            "outputs/f11-test-run.log",
        ):
            self.assertIn(pattern, ignore)

    def test_manifest_has_launcher_and_no_extra_components(self):
        root = ET.parse(MANIFEST).getroot()
        self.assertEqual(root.tag, "manifest")
        self.assertEqual(
            [child.tag for child in root if child.tag != "application"],
            [],
        )
        application = root.find("application")
        self.assertIsNotNone(application)
        self.assertEqual(
            application.attrib[ANDROID_NS + "allowBackup"], "false"
        )
        self.assertEqual(
            application.attrib[ANDROID_NS + "icon"], "@mipmap/ic_launcher"
        )
        self.assertEqual(
            application.attrib[ANDROID_NS + "label"], "@string/app_name"
        )
        components = list(application)
        self.assertEqual([item.tag for item in components], ["activity"])
        activity = components[0]
        self.assertEqual(activity.attrib[ANDROID_NS + "exported"], "true")
        self.assertEqual(
            activity.attrib[ANDROID_NS + "name"],
            ".MainActivity",
        )
        intent = activity.find("intent-filter")
        self.assertIsNotNone(intent)
        actions = {
            item.attrib[ANDROID_NS + "name"]
            for item in intent.findall("action")
        }
        categories = {
            item.attrib[ANDROID_NS + "name"]
            for item in intent.findall("category")
        }
        self.assertEqual(actions, {"android.intent.action.MAIN"})
        self.assertEqual(categories, {"android.intent.category.LAUNCHER"})

    def test_app_declares_no_dangerous_permissions(self):
        manifest_text = MANIFEST.read_text(encoding="utf-8")
        for forbidden in (
            "uses-permission",
            "android.permission.INTERNET",
            "READ_EXTERNAL_STORAGE",
            "WRITE_EXTERNAL_STORAGE",
            "MANAGE_EXTERNAL_STORAGE",
            "android.permission.QUERY_ALL_PACKAGES",
        ):
            self.assertNotIn(forbidden, manifest_text)
        self.assertIn('android:usesCleartextTraffic="false"', manifest_text)

    def test_all_resource_xml_is_well_formed_and_launcher_is_adaptive(self):
        resource_files = list((MAIN / "res").rglob("*.xml"))
        self.assertGreaterEqual(len(resource_files), 6)
        for path in resource_files:
            with self.subTest(path=path.relative_to(ROOT)):
                ET.parse(path)
        icon = ET.parse(MAIN / "res" / "mipmap-anydpi-v26" / "ic_launcher.xml")
        self.assertTrue(icon.getroot().tag.endswith("adaptive-icon"))
        values = ET.parse(MAIN / "res" / "values" / "strings.xml").getroot()
        strings = {item.attrib.get("name") for item in values.findall("string")}
        self.assertTrue({"app_name", "read_only_badge", "refresh"}.issubset(strings))

    def test_snapshot_example_matches_strict_v1_schema(self):
        path = ROOT / "docs" / "examples" / "android-runtime-snapshot-v1.json"
        value = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(set(value), SNAPSHOT_SCHEMA)
        self.assertEqual(value["version"], 1)
        datetime.fromisoformat(value["timestamp"])
        self.assertIn(value["runtime_state"], {"RUNNING", "DEGRADED", "UNKNOWN"})
        self.assertIsInstance(value["active_tasks"], list)
        self.assertIsNone(value["error_state"])
        metrics = value["health_metrics"]
        self.assertEqual(
            set(metrics),
            {"active_task_count", "total_task_count", "provider_status"},
        )
        self.assertEqual(metrics["active_task_count"], len(value["active_tasks"]))
        for task in value["active_tasks"]:
            self.assertEqual(
                set(task),
                {"id", "status", "created_at", "updated_at"},
            )
            self.assertNotIn("description", task)
            datetime.fromisoformat(task["created_at"])
            datetime.fromisoformat(task["updated_at"])
        for provider in metrics["provider_status"].values():
            self.assertEqual(set(provider), {"status", "updated_at"})

    def test_android_snapshot_parser_is_strict_and_bounded(self):
        source = (
            MAIN / "java" / "org" / "agenticai" / "zero" / "data"
            / "RuntimeSnapshot.java"
        ).read_text(encoding="utf-8")
        for required in (
            "requireKeys(root",
            '"runtime_state"',
            '"active_tasks"',
            '"health_metrics"',
            '"error_state"',
            "MAX_TASKS = 100",
            "MAX_PROVIDERS = 20",
            "Instant.parse",
            "unexpected_fields",
        ):
            self.assertIn(required, source)

    def test_local_ipc_requires_peer_uid_pin_and_read_only_request(self):
        client = (
            MAIN / "java" / "org" / "agenticai" / "zero" / "data"
            / "LocalIpcSnapshotDataSource.java"
        ).read_text(encoding="utf-8")
        repository = (
            MAIN / "java" / "org" / "agenticai" / "zero" / "data"
            / "RuntimeSnapshotRepository.java"
        ).read_text(encoding="utf-8")
        main_activity = (
            MAIN / "java" / "org" / "agenticai" / "zero" / "MainActivity.java"
        ).read_text(encoding="utf-8")
        gradle = (APP / "app" / "build.gradle.kts").read_text(encoding="utf-8")
        server = (ROOT / "runtime" / "android_snapshot_ipc.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("getPeerCredentials()", client)
        self.assertIn("peer.getUid() != expectedRuntimeUid", client)
        self.assertIn("SOCKET_TIMEOUT_MS", client)
        self.assertIn("public connect(endpoint, timeout) overload is unsupported", client)
        self.assertIn("socket.connect(new LocalSocketAddress(", client)
        self.assertNotIn(
            "LocalSocketAddress.Namespace.ABSTRACT),\n                    SOCKET_TIMEOUT_MS)",
            client,
        )
        self.assertIn('"snapshot.read"', client)
        self.assertIn("expectedRuntimeUid <= 0", client)
        self.assertIn("catch (IOException | RuntimeException", repository)
        self.assertIn("MockSnapshotDataSource", main_activity)
        self.assertIn("AAZ_RUNTIME_PEER_UID", gradle)
        self.assertIn("?: -1", gradle)
        self.assertIn("allowed_peer_uid", server)
        self.assertIn("socket.SO_PEERCRED", server)
        self.assertIn('"snapshot.read"', server)
        self.assertNotIn('"task.run"', server)
        self.assertNotIn('"approval"', server)

    def test_android_code_contains_no_direct_network_or_mutation_api(self):
        java_sources = list((MAIN / "java").rglob("*.java"))
        self.assertGreaterEqual(len(java_sources), 6)
        source = "\n".join(path.read_text(encoding="utf-8") for path in java_sources)
        for forbidden in (
            "HttpURLConnection",
            "OkHttpClient",
            "java.net.ServerSocket",
            "java.net.Socket;",
            "FileOutputStream",
            "openFileOutput(",
            "ProcessBuilder",
            "Runtime.getRuntime().exec",
            ".executePrepared(",
            ".approve(",
            ".reject(",
            ".writeFile(",
        ):
            self.assertNotIn(forbidden, source)
        self.assertIn("android.net.LocalSocket", source)
        self.assertIn("READ-ONLY", source)
        self.assertNotRegex(source, r"(?i)\bTODO\b")

    def test_gradle_and_cloud_apk_workflow_are_complete(self):
        root_gradle = (APP / "build.gradle.kts").read_text(encoding="utf-8")
        app_gradle = (APP / "app" / "build.gradle.kts").read_text(encoding="utf-8")
        settings = (APP / "settings.gradle.kts").read_text(encoding="utf-8")
        wrapper = (
            APP / "gradle" / "wrapper" / "gradle-wrapper.properties"
        ).read_text(encoding="utf-8")
        workflow = (
            ROOT / ".github" / "workflows" / "build-android-apk.yml"
        ).read_text(encoding="utf-8")
        self.assertIn('id("com.android.application") version "9.4.0"', root_gradle)
        self.assertIn('id("com.android.application")', app_gradle)
        self.assertIn("BuildConfigField(", app_gradle)
        self.assertIn("androidComponents", app_gradle)
        self.assertNotIn("buildConfigField(", app_gradle)
        self.assertIn("compileSdk = 35", app_gradle)
        self.assertIn("minSdk = 26", app_gradle)
        self.assertIn("JavaVersion.VERSION_17", app_gradle)
        self.assertIn('include(":app")', settings)
        self.assertIn("gradle-9.9.3-bin.zip", wrapper)
        for required in (
            "python3 tests/test_android_app_scaffold.py",
            "python3 tests/test_android_ipc_cli.py",
            "setup-java@v5",
            'java-version: "17"',
            "persist-credentials: false",
            "cache-disabled: true",
            "dependency-graph: disabled",
            'gradle-version: "9.9.3"',
            "cmdline-tools/latest/bin/sdkmanager",
            "/usr/local/lib/android/sdk",
            "ANDROID_HOME=%s",
            "ANDROID_SDK_ROOT=%s",
            "GITHUB_ENV",
            "GITHUB_PATH",
            "sdkmanager --sdk_root=\"$ANDROID_HOME\" --licenses",
            'build-tools;36.0.0',
            'platforms;android-35',
            'platform-tools"',
            "scripts/build_android_termux.sh",
            "gradle --no-daemon :app:assembleDebug",
            "actions/upload-artifact@v7.0.2",
            "app-debug.apk",
            "contents: read",
            "runtime_uid:",
            "AAZ_RUNTIME_UID",
            "peer UID",
        ):
            self.assertIn(required, workflow)
        for deprecated in (
            "actions/checkout@v4",
            "actions/setup-java@v4",
            "gradle/actions/setup-gradle@v4",
            "actions/upload-artifact@v4",
            "cache-provider: basic",
            "node-version: 20",
        ):
            self.assertNotIn(deprecated, workflow)
        self.assertNotRegex(workflow, r"(?m)^\s*contents:\s*write\s*$")

    def test_device_diagnostics_are_documented_as_manual_and_safe(self):
        ipc_doc = (ROOT / "docs" / "android-runtime-ipc.md").read_text(
            encoding="utf-8"
        )
        cli = (ROOT / "runtime" / "cli.py").read_text(encoding="utf-8")
        for required in (
            "id -u",
            "dumpsys package org.agenticai.zero",
            "/android-ipc start",
            "/android-ipc status",
            "/android-ipc stop",
            "avc: denied",
            "stat` therefore does not apply",
        ):
            self.assertIn(required, ipc_doc)
        for required in (
            "/android-ipc start <uid>",
            "/android-ipc status",
            "/android-ipc stop",
            "rejected_peer_uids",
            "IPC_BIND_DENIED",
        ):
            self.assertIn(required, cli)

    def test_termux_build_script_is_valid_and_does_not_install_or_delete(self):
        script_path = ROOT / "scripts" / "build_android_termux.sh"
        script = script_path.read_text(encoding="utf-8")
        result = subprocess.run(
            ["bash", "-n", str(script_path)],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        for required in (
            'aapt2_bin="$PREFIX/bin/aapt2"',
            'aapt2_info="$("$aapt2_bin" version 2>&1)"',
            "ANDROID_HOME/platforms/android-35/android.jar",
            "ANDROID_HOME/build-tools/36.0.0",
            "javac",
            "GRADLE_BIN",
            'gradle_version',
            'gradle_version" == "9.9.3"',
            "--no-daemon",
            "-Xmx1536m",
            "-XX:MaxMetaspaceSize=512m",
            "-Pandroid.aapt2FromMavenOverride=",
            'RUNTIME_UID',
            "-PaazRuntimeUid=",
            "AAZ_GRADLE_OFFLINE",
            "AAZ_PREFLIGHT_ONLY",
            "app-debug.apk",
            "adb install -r",
            "termux-open",
        ):
            self.assertIn(required, script)
        self.assertNotRegex(script, r"(?m)^\s*pkg\s+install\b")
        self.assertNotRegex(script, r"(?m)^\s*(curl|wget)\b")
        self.assertNotIn("rm -f", script)

    def test_termux_build_documentation_covers_setup_and_troubleshooting(self):
        readme = (APP / "README.md").read_text(encoding="utf-8")
        for required in (
            "Build Lokal di Android (Termux / ARM64)",
            "pkg install openjdk-17 gradle aapt2",
            "pkg show gradle",
            "AGP 9.4.0",
            "Gradle 9.9.3",
            "ANDROID_HOME",
            "android-35/android.jar",
            "build-tools/36.0.0",
            "bash scripts/build_android_termux.sh",
            "AAZ_PREFLIGHT_ONLY=1",
            "RUNTIME_UID=",
            "AAZ_GRADLE_OFFLINE=1",
            "OOM",
            "aapt2",
        ):
            self.assertIn(required, readme)


if __name__ == "__main__":
    unittest.main()
