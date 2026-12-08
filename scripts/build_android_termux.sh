#!/usr/bin/env bash
set -euo pipefail

fail() {
    printf 'ERROR: %s\n' "$*" >&2
    exit 1
}

note() {
    printf 'AAZ Android: %s\n' "$*"
}

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd -P)"
ANDROID_APP_DIR="$REPO_ROOT/android-app"

[[ -d "$ANDROID_APP_DIR" ]] || fail "Project folder missing: $ANDROID_APP_DIR"

machine="$(uname -m 2>/dev/null || true)"
case "$machine" in
    aarch64|arm64) ;;
    *) fail "Termux ARM64 expected; detected '${machine:-unknown}'." ;;
esac

[[ -n "${PREFIX:-}" && -d "$PREFIX/bin" ]] \
    || fail "Termux PREFIX is unset. Run this script from a Termux shell."

java_bin="$(command -v java || true)"
javac_bin="$(command -v javac || true)"
[[ -n "$java_bin" && -x "$java_bin" ]] \
    || fail "Java is missing. In Termux, install the supported JDK with: pkg install openjdk-17"
[[ -n "$javac_bin" && -x "$javac_bin" ]] \
    || fail "JDK compiler javac is missing. In Termux, install: pkg install openjdk-17"

java_version="$("$java_bin" -version 2>&1 || true)"
javac_version="$("$javac_bin" -version 2>&1 || true)"
if ! grep -Eq 'version "17([.]|")|openjdk 17([.]| )' <<<"$java_version"; then
    fail "JDK 17 is required. Detected java output: ${java_version%%$'\n'*}"
fi
if ! grep -Eq '^javac 17([.]|$)' <<<"$javac_version"; then
    fail "javac 17 is required. Detected: ${javac_version%%$'\n'*}"
fi
note "JDK 17 found."

if [[ -n "${GRADLE_BIN:-}" ]]; then
    gradle_bin="$GRADLE_BIN"
    [[ "$gradle_bin" = /* && -x "$gradle_bin" ]] \
        || fail "GRADLE_BIN must be an executable absolute path to a verified Gradle installation."
else
gradle_bin="$(command -v gradle || true)"
fi
[[ -n "$gradle_bin" && -x "$gradle_bin" ]] \
    || fail "Gradle is missing. Check the Termux candidate with 'pkg show gradle'; install only Gradle 9.9.3 using the configured package source. This script will not download Gradle."
gradle_info="$("$gradle_bin" --version 2>&1)" \
    || fail "Could not run Gradle. Check the Termux Gradle installation."
if ! grep -Eq '^(JVM|Launcher JVM):[[:space:]]*17([.]|$)' <<<"$gradle_info"; then
    fail "Gradle launcher must use JDK 17; check JAVA_HOME and the selected Gradle executable."
fi
daemon_jvm_line="$(grep -E '^Daemon JVM:' <<<"$gradle_info" || true)"
if [[ -n "$daemon_jvm_line" ]] \
    && ! grep -Eq 'Daemon JVM:.*(17[.]|java-17|jdk-17)' <<<"$daemon_jvm_line"; then
    fail "Gradle daemon must use JDK 17; check the selected Gradle Java home."
fi
gradle_version="$(awk '/^Gradle / { print $2; exit }' <<<"$gradle_info")"
[[ "$gradle_version" == "9.9.3" ]] \
    || fail "This build is pinned to AGP 9.4.0 with verified Gradle 9.9.3; detected '${gradle_version:-unknown}'. Set GRADLE_BIN to a verified Gradle 9.9.3 executable or use the GitHub Actions workflow. No download is attempted."
note "Gradle 9.9.3 found."

aapt2_bin="$PREFIX/bin/aapt2"
[[ -x "$aapt2_bin" ]] \
    || fail "Termux ARM64 aapt2 not found at $aapt2_bin. If available in your configured Termux repositories, install with: pkg install aapt2"
aapt2_info="$("$aapt2_bin" version 2>&1)" \
    || fail "aapt2 exists but cannot execute. Check its Termux package/architecture."
aapt2_version="${aapt2_info%%$'\n'*}"
note "Termux aapt2 executable: $aapt2_version"

[[ -n "${ANDROID_HOME:-}" ]] \
    || fail "ANDROID_HOME is unset. Point it to an already-provisioned Android SDK; this script does not download one."
[[ "$ANDROID_HOME" = /* && -d "$ANDROID_HOME" ]] \
    || fail "ANDROID_HOME must be an existing absolute SDK directory."
if [[ -n "${ANDROID_SDK_ROOT:-}" && "$ANDROID_SDK_ROOT" != "$ANDROID_HOME" ]]; then
    fail "ANDROID_SDK_ROOT and ANDROID_HOME differ. Set both to the same SDK directory."
fi
android_jar="$ANDROID_HOME/platforms/android-35/android.jar"
[[ -r "$android_jar" ]] \
    || fail "Android API 35 platform missing: $android_jar. Provision SDK platform 35 from a trusted source, then retry."
build_tools="$ANDROID_HOME/build-tools/36.0.0"
[[ -d "$build_tools" ]] \
    || fail "Android Build Tools 36.0.0 missing at $build_tools. Provision them from a trusted SDK source, then retry."
note "Android SDK API 35 and Build Tools 36.0.0 found."

if [[ -n "${RUNTIME_UID:-}" ]]; then
    [[ "$RUNTIME_UID" =~ ^[0-9]{1,10}$ ]] \
        || fail "RUNTIME_UID must be 1–10 ASCII decimal digits; do not guess this UID."
    runtime_uid=$((10#$RUNTIME_UID))
    (( runtime_uid > 0 && runtime_uid <= 2147483647 )) \
        || fail "RUNTIME_UID is outside the supported positive UID range."
    note "Runtime peer UID pin supplied (value omitted from output)."
else
    runtime_uid=""
    note "RUNTIME_UID is unset; APK remains MOCK / DISCONNECTED by default."
fi

if [[ "${AAZ_GRADLE_OFFLINE:-0}" != "0" && "${AAZ_GRADLE_OFFLINE:-0}" != "1" ]]; then
    fail "AAZ_GRADLE_OFFLINE must be 0 or 1."
fi
if [[ "${AAZ_PREFLIGHT_ONLY:-0}" != "0" && "${AAZ_PREFLIGHT_ONLY:-0}" != "1" ]]; then
    fail "AAZ_PREFLIGHT_ONLY must be 0 or 1."
fi

if [[ "${AAZ_PREFLIGHT_ONLY:-0}" == "1" ]]; then
    note "Preflight passed. No Gradle build was started."
    exit 0
fi

apk_path="$ANDROID_APP_DIR/app/build/outputs/apk/debug/app-debug.apk"

gradle_args=(
    --no-daemon
    '-Dorg.gradle.jvmargs=-Xmx1536m -XX:MaxMetaspaceSize=512m -Dfile.encoding=UTF-8'
    "-Pandroid.aapt2FromMavenOverride=$aapt2_bin"
)
if [[ -n "$runtime_uid" ]]; then
    gradle_args+=("-PaazRuntimeUid=$runtime_uid")
fi
if [[ "${AAZ_GRADLE_OFFLINE:-0}" == "1" ]]; then
    gradle_args+=(--offline)
fi
gradle_args+=(":app:assembleDebug")

note "Building locally with a 1536 MiB heap and 512 MiB metaspace cap."
if [[ "${AAZ_GRADLE_OFFLINE:-0}" == "1" ]]; then
    note "Gradle offline mode enabled; all plugin/dependency artifacts must already be cached."
else
    note "Gradle may resolve declared Android plugins from configured public Maven repositories."
fi
(
    cd "$ANDROID_APP_DIR"
    "$gradle_bin" "${gradle_args[@]}"
)

[[ -s "$apk_path" ]] \
    || fail "Gradle finished without producing a non-empty app-debug.apk at $apk_path"

apk_bytes="$(wc -c <"$apk_path" | tr -d '[:space:]')"
note "APK created: $apk_path ($apk_bytes bytes)"
printf 'Install with ADB: adb install -r "%s"\n' "$apk_path"
if command -v termux-open >/dev/null 2>&1; then
    printf 'Open Android installer: termux-open "%s"\n' "$apk_path"
else
    printf 'Copy/open this APK with an Android package installer: "%s"\n' "$apk_path"
fi
