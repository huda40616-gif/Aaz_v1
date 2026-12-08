# AAZ Android — read-only dashboard

Native Java Android app source for a **strictly read-only** AAZ status view.

## Architecture

- **UI:** one dashboard with Runtime connection state, current snapshot time,
  active tasks, provider health labels, bounded error state, a permanent
  `READ-ONLY` indicator, and manual Refresh.
- **Repository:** tries `LocalIpcSnapshotDataSource`; every unavailable or
  invalid IPC result is visibly presented through `MockSnapshotDataSource`
  with source `MOCK` and a disconnected state. Fallback data is synthetic and
  is never labelled as live Runtime data.
- **IPC:** abstract Unix-domain socket `aaz.runtime.snapshot.v1`; one
  `snapshot.read` request per connection. Android verifies Runtime
  `SO_PEERCRED` UID against a build-time pin. Runtime verifies the Android
  peer UID against an Owner-provisioned pin.
- **Default:** `AAZ_RUNTIME_PEER_UID=-1`, so IPC is disabled and the app opens
  in labelled mock/disconnected mode.
- **Runtime server:** `runtime/android_snapshot_ipc.py` is an opt-in component.
  `AgentRuntime.create_android_snapshot_ipc_server(...)` constructs the
  listener but does not start a serving thread. Owner-controlled bootstrap and
  both UID pins are still required.

See [`../docs/android-runtime-ipc.md`](../docs/android-runtime-ipc.md) for the
wire schema, trust assumptions, and limitations. Android SELinux, abstract
socket reachability, and real peer credentials have not been verified on a
device. Keep live IPC disabled until the separate platform authorization and
test evidence exist. The public Android API does not implement a
`LocalSocket` connect-timeout overload, so attempts run on a background
executor and Refresh serializes them; verify this behavior on-device.

The UI has no task submission, approval, shell, file access, or mutation
endpoint. No `INTERNET`, storage, or other dangerous permission is declared.
Refresh performs only the read-only snapshot request.

## Build configuration

- Android Gradle Plugin: `9.4.0`
- Gradle: `9.9.3`
- JDK: `17`
- Android SDK: API `35`
- Android Build Tools: `36.0.0`
- Minimum Android API: `26`
- Java only; no third-party app dependencies

There is a `gradle/wrapper/gradle-wrapper.properties` distribution declaration,
but no wrapper scripts or wrapper JAR are included. The CI workflow therefore
uses the `gradle` command directly.

## Build Lokal di Android (Termux / ARM64)

The helper script checks the local toolchain and exits with a specific
diagnostic if a prerequisite is missing. It **does not** install packages,
download an SDK, delete prior APKs, or install the result.

### Prasyarat

- Termux ARM64 (`uname -m` should report `aarch64`).
- JDK 17, including `java` and `javac`; Gradle launcher/daemon must also use
  that JDK.
- Gradle `9.9.3`.
- Termux ARM64 `aapt2` at `$PREFIX/bin/aapt2`.
- An already-provisioned Android SDK with:
  `$ANDROID_HOME/platforms/android-35/android.jar` and
  `$ANDROID_HOME/build-tools/36.0.0/`.

The script checks that Termux `aapt2` runs, but it cannot prove that this
package's AAPT2 is fully compatible with AGP 9.4.0 until an actual build is
performed.

If Termux packages are missing and are available in the user's configured,
trusted Termux repositories, check the candidate versions and install them
manually:

```sh
pkg show gradle
pkg install openjdk-17 gradle aapt2
```

AGP 9.4.0 officially requires Gradle 9.6.0 or newer; Gradle 9.9.3 is covered
by the Gradle Android-plugin compatibility matrix. AGP 9.4.0 requires SDK Build
Tools 36.0.0 and supports API level 35. The script pins the local build to
Gradle 9.9.3 and fails closed on other Gradle versions. Check `pkg show gradle`
before installing; do not assume the repository candidate matches.

Provide the existing SDK path explicitly; do not assume the script can create
or download it:

```sh
export ANDROID_HOME="/absolute/path/to/your/android-sdk"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
```

### Build APK

From the project root:

```sh
bash scripts/build_android_termux.sh
```

Default mode leaves `AAZ_RUNTIME_PEER_UID=-1`, so the resulting APK remains
`MOCK / DISCONNECTED` and read-only.

To opt into a Runtime UID pin, only after independently verifying the Runtime
UID and obtaining authorization:

```sh
RUNTIME_UID="$(id -u)" bash scripts/build_android_termux.sh
```

The script validates that the UID is a positive decimal integer and passes it
to Gradle as `-PaazRuntimeUid=...`. Runtime must separately be started with
the verified Android app UID using `/android-ipc start APP_UID`. Never guess
or copy a UID from an IPC response.

To select an already-installed, verified Gradle 9.9.3 executable:

```sh
GRADLE_BIN="$HOME/tools/gradle-9.9.3/bin/gradle" \
RUNTIME_UID="$(id -u)" \
bash scripts/build_android_termux.sh
```

If all Gradle plugins/dependencies are already cached, an offline attempt is
available:

```sh
AAZ_GRADLE_OFFLINE=1 bash scripts/build_android_termux.sh
```

To verify all local prerequisites without starting a build:

```sh
AAZ_PREFLIGHT_ONLY=1 bash scripts/build_android_termux.sh
```

Otherwise Gradle may resolve declared plugins/dependencies from the configured
public repositories. The script itself does not fetch or install toolchain
packages. It invokes Gradle with `--no-daemon`, a default 1536 MiB heap,
512 MiB metaspace cap, and
`-Pandroid.aapt2FromMavenOverride="$PREFIX/bin/aapt2"`.

Successful builds create:

```text
android-app/app/build/outputs/apk/debug/app-debug.apk
```

The script prints `adb install -r ...` and, when available, `termux-open ...`
commands. Installation is always a separate user action.

### Troubleshooting

- **JDK/Gradle/aapt2 missing or wrong version:** follow the specific preflight
  message. Check the Termux package candidate version before `pkg install`;
  the script never invokes `pkg install`.
- **`ANDROID_HOME` or `android.jar` missing:** point `ANDROID_HOME` to an
  already-provisioned SDK containing API 35 and Build Tools 36.0.0.
- **`aapt2` exec/architecture error:** check `$PREFIX/bin/aapt2` is the
  executable from the configured Termux ARM64 package repository; do not use
  an unverified downloaded binary. The observed local version was
  `2.20-android-16.0.0_r4`; AGP compatibility remains unverified until the
  build completes.
- **OOM:** close other memory-heavy apps and retry; the default JVM caps are
  1536 MiB heap and 512 MiB metaspace. Do not raise them blindly. If the device
  still cannot build, use the configured GitHub Actions workflow instead.
- **Live IPC still shows mock:** the build pin is only the Runtime UID. Obtain
  the installed app UID through authorized ADB diagnostics and start the
  existing Runtime CLI with `/android-ipc start APP_UID`. See
  `../docs/android-runtime-ipc.md`. SELinux/DAC denials are not fixed by this
  script.

### Optional Runtime UID pin

Only configure this after the Owner has independently verified the Runtime
server UID and authorized device testing. In GitHub Actions, pass the
verified Termux/Runtime UID as the manual workflow input `runtime_uid`. For a
local Termux build, set `RUNTIME_UID` when invoking
`scripts/build_android_termux.sh` as shown above; the script maps it to the
Gradle property `aazRuntimeUid`.

The default build has no Runtime UID pin and cannot connect to Runtime. The
Runtime server must separately be configured with the Android app UID. Never
take either UID from an IPC message.

## CI APK artifact

`.github/workflows/build-android-apk.yml` runs the static tests, installs
Java/Android SDK/Gradle on a GitHub-hosted runner, builds `app-debug.apk`, and
stores the APK as artifact `aaz-android-debug-apk` for seven days. On manual
dispatch, leave `runtime_uid` blank for mock-only mode or enter the
Owner-verified Runtime UID for authenticated IPC. Push/PR builds are
mock-only. The workflow is configured but has **not** been run or pushed from
this session. Cloud CI transfers repository source to its runner when
triggered; this is the explicitly requested CI boundary.

To obtain and install the APK after a successful workflow run:

1. Open the repository's **Actions** page and select **Build AAZ Android APK**.
2. Open the successful run and download `aaz-android-debug-apk`.
3. Extract `app-debug.apk` and open it on the Android device.
4. If Android prompts, allow installs for the file manager/browser used for
   this one-time installation, review the package name `org.agenticai.zero`,
   then install.

The APK is a debug build, not a Play Store/release-signed package. The default
artifact is mock/disconnected unless the Runtime UID is explicitly pinned.
Because the runner's debug signing key is ephemeral, uninstall an older
debug-signed build before installing a build signed with a different
runner-generated key.

## Live IPC verification (manual and opt-in)

1. In the Termux app that will run AAZ, get its UID with `id -u`.
2. After installing the app, use ADB from an authorized shell to get the
   Android app UID:

   ```sh
   adb shell dumpsys package org.agenticai.zero | grep -m1 'userId='
   ```
3. Re-run the workflow with the Termux UID as `runtime_uid`, download the
   resulting APK, and install it. The Runtime UID pin is built in; it is not
   accepted from app data or the IPC request.
4. Start the existing Runtime CLI and run `/android-ipc start APP_UID`, replacing
   `APP_UID` with the verified decimal Android app UID. Check
   `/android-ipc status`, then tap **Refresh** in the app. Use
   `/android-ipc stop` to stop the listener.

Both UIDs must be verified out-of-band. The app UID can change after
uninstall/reinstall. `IPC_PEER_UID_MISMATCH` or `IPC_UNAVAILABLE` means the app
stays in labelled mock mode. Check only filtered Android AVC-denial records
as documented in `docs/android-runtime-ipc.md`; do not weaken SELinux or use
unauthenticated network fallback.

## Local environment verification

The latest `AAZ_PREFLIGHT_ONLY=1` run confirmed JDK 17, Gradle `9.9.3`, and
executable `$PREFIX/bin/aapt2` (`2.20-android-16.0.0_r4`); it stopped because
`ANDROID_HOME` is unset.
The API 35 `android.jar` and Build Tools 36.0.0 checks therefore remain
unverified. No toolchain was installed and no APK/device build was claimed.
Static checks and synthetic Unix-socket protocol tests are not a substitute
for an Android build.
