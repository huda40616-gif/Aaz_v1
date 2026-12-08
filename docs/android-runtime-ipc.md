# Android ↔ AAZ Runtime: Read-only IPC Contract

**Version:** 1

**Status:** Design + source implementation; platform acceptance is pending.
**Scope:** Android dashboard may retrieve status only. It cannot submit tasks,
approve actions, invoke tools, or write files.

## 1. Runtime data currently available

- `TaskManager.list_tasks()` exposes task objects with `id`, `status`,
  `created_at`, and `updated_at`. Task descriptions, results, metadata, and
  prepared action arguments are not needed by this contract and must not be
  serialized.
- `HealthMonitor.get_all_statuses()` exposes provider status labels and
  timestamps. The monitor is passive; these are not active health probes.
- Runtime construction and task state exist in-process. There is no existing
  Android IPC service, authenticated client enrollment, or health-metric
  endpoint.
- Tasks may be in memory or persisted in SQLite. IPC exposes only a bounded
  status projection, not the database or audit log.

## 2. IPC choice and trust assumptions

The candidate transport is an **abstract-namespace Unix domain stream
socket** named `aaz.runtime.snapshot.v1`:

- Android client: `android.net.LocalSocket` using
  `LocalSocketAddress.Namespace.ABSTRACT`.
- Runtime server: Python `AF_UNIX/SOCK_STREAM`, bound to the corresponding
  abstract address.
- Both peers use kernel peer credentials (`SO_PEERCRED`) before accepting
  data. The Android app pins the expected Runtime UID; Runtime pins the
  enrolled Android app UID. Missing, invalid, or mismatched UID pinning disables
  IPC and returns an explicit disconnected state.
- UID pins are trusted configuration supplied out-of-band by the Owner. They
  must not come from the request, environment data returned by the peer, or
  the snapshot itself. The protocol is disabled by default until both pins are
  provisioned.
- There is no filesystem socket path, TCP listener, Internet permission,
  external fallback, or automatic service startup.

This design is **not yet an Android OS security claim**. Android SELinux,
abstract-socket reachability, actual app/runtime UIDs, and peer-credential
behavior must be verified on the authorized device/container before enabling
the feature. If the platform blocks the transport or credentials cannot be
verified, keep IPC disabled. Do not silently downgrade to unauthenticated
local HTTP, a shared directory, or caller-supplied UID.

If Android/Termux cannot reliably expose or pin peer credentials, use a
separately packaged Android Bound Service protected by a signature-level
permission after the Runtime is moved into a compatible Android package.
That is a different architecture and requires its own implementation and
Owner approval.

## 3. Wire protocol

One request and one response are exchanged per socket connection, each
UTF-8 JSON followed by `\n`. Frames are bounded to 1 KiB request and 32 KiB
response. Runtime applies a two-second total deadline to reading the request;
Android applies a two-second read timeout. Android's public
`LocalSocket.connect(endpoint, timeout)` overload is unsupported, so the
connect call has no hard client-side timeout and must remain off the UI thread.
The Refresh button serializes requests; this behavior still requires device
verification. Duplicate JSON object keys,
unknown request fields, unsupported versions, malformed JSON, excess bytes,
and peer UID mismatch are rejected.

Request:

```json
{"version":1,"type":"snapshot.read"}
```

Successful response schema:

```json
{
  "version": 1,
  "timestamp": "2026-12-08T12:00:00+00:00",
  "runtime_state": "RUNNING",
  "active_tasks": [
    {
      "id": "opaque-task-id",
      "status": "running",
      "created_at": "2026-12-08T11:58:00+00:00",
      "updated_at": "2026-12-08T11:59:00+00:00"
    }
  ],
  "health_metrics": {
    "active_task_count": 1,
    "total_task_count": 3,
    "provider_status": {
      "llama_cpp": {"status": "unknown", "updated_at": null}
    }
  },
  "error_state": null
}
```

`runtime_state` is one of `RUNNING`, `DEGRADED`, or `UNKNOWN`. Active task
statuses must be values from the Runtime `TaskStatus` enum and must not be
terminal. Provider health labels must be values from `HealthStatus`.
`error_state`, when non-null, contains only a bounded generic `code` and
`message`; it must not contain exception text, prompts, credentials, paths,
task descriptions, or file contents.

The response contains no approvals, user content, task descriptions, audit
events, credentials, or write capabilities. The Android parser rejects
unknown fields and invalid enum values.

## 4. Strict read-only boundary

- The only accepted request type is `snapshot.read`.
- No `run`, `approve`, `reject`, `write`, `edit`, `delete`, shell, or generic
  command endpoint exists.
- Android UI has no control that mutates Runtime state. Refresh repeats only
  the read request.
- IPC server is not started automatically. Owner-controlled Runtime bootstrap
  must explicitly create it with a valid allowlisted Android UID.
- Android app build defaults to IPC disabled until a Runtime UID is explicitly
  configured. A connection failure or invalid frame shows a clearly labelled
  `MOCK / DISCONNECTED` snapshot; mock data is never presented as live Runtime
  data.
- The mock provider is a UI fallback only. It cannot prepare or execute a
  Runtime action.

## 5. Acceptance and limitations

Source/static checks and synthetic Unix-socket tests can verify protocol
handling and fail-closed behavior. They do not prove Android SELinux policy,
UID enrollment, process isolation, or deployability. Keep OS-level acceptance
`INCONCLUSIVE` until the separate A-05/CP-I authorization and device evidence
exist.

## 6. Owner-operated device diagnostics (manual; not run by this build)

The socket uses the Linux/Android **abstract namespace**, not a filesystem
socket path. `stat` therefore does not apply. Do not change SELinux mode,
permissions, UID, or Android package policy to make a connection succeed.

### Find the two UIDs

1. In the Termux app that runs AAZ, run `id -u`. This is the Runtime server UID
   to pin into the Android APK.
2. From an authorized ADB shell after installing package
   `org.agenticai.zero`, run:

   ```sh
   adb shell pm list packages -U | grep -E 'org\.agenticai\.zero|termux'
   adb shell dumpsys package org.agenticai.zero | grep -m1 'userId='
   ```

   The package list can also identify the installed Termux flavor. Use its
   `userId` only if you need to confirm the `id -u` result. If the package is
   not found or ADB is unavailable, stop; do not guess either UID.

### Build a Runtime-pinned APK and start the listener

1. In GitHub Actions, choose **Build AAZ Android APK → Run workflow** and enter
   the verified Termux/Runtime UID in `runtime_uid`. Leave it blank only for a
   mock/disconnected-only APK.
2. Download the successful `aaz-android-debug-apk` artifact and install
   `app-debug.apk`. The artifact is debug-signed; uninstall an older
   differently signed debug build if Android rejects the update.
3. In the existing AAZ Runtime CLI, manually run
   `/android-ipc start <org.agenticai.zero-app-uid>` using the UID from ADB.
   The listener exists only while this Runtime process is running. It is not
   started at boot or by the Android app.
4. Run `/android-ipc status` in the CLI, then tap **Refresh** in the app.
   The app should show `RUNTIME · AUTHENTICATED IPC`; a missing pin or failed
   connection remains clearly `MOCK · RUNTIME DISCONNECTED`.
5. Stop the listener with `/android-ipc stop` or exit the Runtime CLI.

### Troubleshooting

- `IPC_NOT_CONFIGURED`: APK was built without a positive Runtime UID pin.
- `IPC_PEER_UID_MISMATCH`: the Runtime-reported peer UID did not match the
  APK's Runtime UID pin. Check both package UIDs; rebuild/reinstall only with
  verified values.
- `/android-ipc status` reports `rejected_peer_uids` and the last observed
  peer UID. A mismatched client receives no snapshot data.
- `IPC_BIND_DENIED` or `socket_accept_error`: likely a platform/DAC/SELinux
  restriction. From an authorized ADB shell, inspect only matching denial
  records, for example:

  ```sh
  adb logcat -d -b all | grep -Ei 'avc: denied.*(org\.agenticai\.zero|termux|aaz\.runtime\.snapshot\.v1)'
  adb shell cat /proc/net/unix | grep 'aaz.runtime.snapshot.v1'
  ```

  Do not share full logcat output; it may contain unrelated private data. If
  logs are unavailable or no cause is clear, report `INCONCLUSIVE` and keep
  IPC disabled. Never disable SELinux, request root, or replace this transport
  with unauthenticated networking.
