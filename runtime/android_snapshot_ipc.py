"""Opt-in, peer-UID-authenticated, read-only Android snapshot IPC.

Nothing in AgentRuntime starts this listener automatically. An Owner-controlled
bootstrap must provide the pinned Android app UID and explicitly instantiate
the server after platform validation.
"""

from __future__ import annotations

import json
import re
import socket
import struct
import threading
import time
from datetime import datetime, timezone
from typing import Any

from runtime.task_manager import TERMINAL_STATUSES


PROTOCOL_VERSION = 1
DEFAULT_SOCKET_NAME = "aaz.runtime.snapshot.v1"
MAX_REQUEST_BYTES = 1024
MAX_RESPONSE_BYTES = 32 * 1024
MAX_ACTIVE_TASKS = 100
MAX_PROVIDER_STATUSES = 20
SOCKET_TIMEOUT_SECONDS = 2.0
_PROVIDER_ID = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
_REQUEST_FIELDS = {"version", "type"}


class SnapshotIpcError(RuntimeError):
    """Read-only Android IPC protocol or peer-authentication failure."""


def _iso_timestamp(value: Any) -> str:
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            parsed = None
        if parsed is not None:
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc).isoformat()
    return datetime.now(timezone.utc).isoformat()


def build_runtime_snapshot(runtime: Any, health_monitor: Any | None = None) -> dict:
    """Build the minimal content-free status projection for the wire protocol."""
    task_manager = getattr(runtime, "tasks", None)
    list_tasks = getattr(task_manager, "list_tasks", None)
    if not callable(list_tasks):
        raise SnapshotIpcError("runtime_state_unavailable")

    tasks = list_tasks()
    active = [
        task for task in tasks
        if getattr(task, "status", None) not in TERMINAL_STATUSES
    ]
    active.sort(key=lambda task: _iso_timestamp(getattr(task, "updated_at", None)))

    active_rows = []
    for task in active[:MAX_ACTIVE_TASKS]:
        status = getattr(task, "status", None)
        status_value = getattr(status, "value", status)
        task_id = getattr(task, "id", None)
        if (
            not isinstance(task_id, str)
            or not task_id
            or len(task_id) > 128
            or not isinstance(status_value, str)
        ):
            continue
        active_rows.append({
            "id": task_id,
            "status": status_value,
            "created_at": _iso_timestamp(getattr(task, "created_at", None)),
            "updated_at": _iso_timestamp(getattr(task, "updated_at", None)),
        })

    providers: dict[str, dict[str, str | None]] = {}
    get_all = getattr(health_monitor, "get_all_statuses", None)
    if callable(get_all):
        try:
            statuses = get_all()
        except Exception:
            statuses = {}
        if isinstance(statuses, dict):
            for provider_id, value in list(statuses.items())[:MAX_PROVIDER_STATUSES]:
                if not isinstance(provider_id, str) or not _PROVIDER_ID.fullmatch(provider_id):
                    continue
                try:
                    status, updated_epoch = value
                    status_value = getattr(status, "value", status)
                    if not isinstance(status_value, str) or len(status_value) > 40:
                        continue
                    updated_at = (
                        datetime.fromtimestamp(float(updated_epoch), timezone.utc).isoformat()
                        if float(updated_epoch) > 0
                        else None
                    )
                except (TypeError, ValueError, OverflowError):
                    continue
                providers[provider_id] = {
                    "status": status_value,
                    "updated_at": updated_at,
                }

    return {
        "version": PROTOCOL_VERSION,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "runtime_state": "RUNNING",
        "active_tasks": active_rows,
        "health_metrics": {
            # active_task_count describes the bounded projection returned above.
            "active_task_count": len(active_rows),
            "total_task_count": len(tasks),
            "provider_status": providers,
        },
        "error_state": None,
    }


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SnapshotIpcError("duplicate_json_key")
        result[key] = value
    return result


def _read_frame(
    client: socket.socket,
    limit: int,
    deadline: float,
) -> bytes:
    chunks = bytearray()
    while len(chunks) <= limit:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise SnapshotIpcError("request_timeout")
        client.settimeout(remaining)
        value = client.recv(1)
        if not value:
            raise SnapshotIpcError("truncated_request")
        if value == b"\n":
            return bytes(chunks)
        chunks.extend(value)
    raise SnapshotIpcError("request_too_large")


class AndroidSnapshotIpcServer:
    """One-request-per-connection abstract Unix socket server.

    Instantiation binds a local listener. Do not construct it automatically in
    AgentRuntime; enable only with Owner-pinned Android UID configuration.
    """

    def __init__(
        self,
        runtime: Any,
        *,
        allowed_peer_uid: int,
        health_monitor: Any | None = None,
        socket_name: str = DEFAULT_SOCKET_NAME,
    ) -> None:
        if not isinstance(allowed_peer_uid, int) or isinstance(allowed_peer_uid, bool):
            raise SnapshotIpcError("peer_uid_not_configured")
        if allowed_peer_uid <= 0:
            raise SnapshotIpcError("peer_uid_not_configured")
        if not isinstance(socket_name, str) or not _PROVIDER_ID.fullmatch(socket_name):
            raise SnapshotIpcError("socket_name_invalid")
        if not hasattr(socket, "SO_PEERCRED"):
            raise SnapshotIpcError("peer_credentials_unsupported")
        if not hasattr(socket, "AF_UNIX"):
            raise SnapshotIpcError("unix_socket_unsupported")

        self.runtime = runtime
        self.allowed_peer_uid = allowed_peer_uid
        self.health_monitor = health_monitor
        self.socket_name = socket_name
        self._closed = threading.Event()
        self._diagnostics_lock = threading.Lock()
        self._accepted_connections = 0
        self._authenticated_connections = 0
        self._rejected_peer_uids = 0
        self._rejected_requests = 0
        self._last_peer_uid: int | None = None
        self._last_error_code = "none"
        self._listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            # Leading NUL selects Linux/Android abstract namespace; no path
            # is created on disk.
            self._listener.bind("\0" + socket_name)
            self._listener.listen(4)
            self._listener.settimeout(0.25)
        except Exception:
            self._listener.close()
            raise

    def serve_once(self) -> bool:
        """Serve one request; return False only when listener is stopping."""
        if self._closed.is_set():
            return False
        try:
            client, _address = self._listener.accept()
        except socket.timeout:
            return not self._closed.is_set()
        except OSError:
            self._set_error("socket_accept_error")
            return False

        with client:
            with self._diagnostics_lock:
                self._accepted_connections += 1
            client.settimeout(SOCKET_TIMEOUT_SECONDS)
            try:
                peer = client.getsockopt(
                    socket.SOL_SOCKET,
                    socket.SO_PEERCRED,
                    struct.calcsize("3i"),
                )
                _pid, peer_uid, _gid = struct.unpack("3i", peer)
            except (OSError, struct.error):
                self._set_error("peer_credentials_unavailable")
                return True

            if peer_uid != self.allowed_peer_uid:
                # Close without disclosing listener details to an unauthenticated peer.
                with self._diagnostics_lock:
                    self._rejected_peer_uids += 1
                    self._last_peer_uid = peer_uid
                    self._last_error_code = "peer_uid_mismatch"
                return True

            with self._diagnostics_lock:
                self._authenticated_connections += 1
                self._last_peer_uid = peer_uid
            try:
                request_raw = _read_frame(
                    client,
                    MAX_REQUEST_BYTES,
                    time.monotonic() + SOCKET_TIMEOUT_SECONDS,
                )
                request = json.loads(
                    request_raw.decode("utf-8"),
                    object_pairs_hook=_reject_duplicate_keys,
                    parse_constant=lambda _value: (_ for _ in ()).throw(
                        SnapshotIpcError("nonstandard_json_constant")
                    ),
                )
                if (
                    not isinstance(request, dict)
                    or set(request) != _REQUEST_FIELDS
                    or type(request.get("version")) is not int
                    or request.get("version") != PROTOCOL_VERSION
                    or request.get("type") != "snapshot.read"
                ):
                    raise SnapshotIpcError("request_not_allowed")
                response = build_runtime_snapshot(
                    self.runtime,
                    self.health_monitor,
                )
                encoded = (
                    json.dumps(
                        response,
                        ensure_ascii=False,
                        allow_nan=False,
                        separators=(",", ":"),
                    ).encode("utf-8")
                    + b"\n"
                )
                if len(encoded) > MAX_RESPONSE_BYTES:
                    raise SnapshotIpcError("response_too_large")
                client.sendall(encoded)
                self._set_error("none")
            except Exception:
                # Fail closed and do not send exception text or sensitive state.
                with self._diagnostics_lock:
                    self._rejected_requests += 1
                self._set_error("request_rejected")
                try:
                    client.sendall(b'{"error":"request_rejected"}\n')
                except OSError:
                    pass
        return True

    def serve_forever(self) -> None:
        """Serve sequential read requests until close() is called."""
        while self.serve_once():
            pass

    def close(self) -> None:
        self._closed.set()
        try:
            self._listener.close()
        except OSError:
            pass

    def diagnostics(self) -> dict[str, Any]:
        """Return bounded in-process listener diagnostics for the local CLI."""
        with self._diagnostics_lock:
            return {
                "socket_name": self.socket_name,
                "allowed_peer_uid": self.allowed_peer_uid,
                "bound": not self._closed.is_set(),
                "accepted_connections": self._accepted_connections,
                "authenticated_connections": self._authenticated_connections,
                "rejected_peer_uids": self._rejected_peer_uids,
                "rejected_requests": self._rejected_requests,
                "last_peer_uid": self._last_peer_uid,
                "last_error_code": self._last_error_code,
            }

    def _set_error(self, code: str) -> None:
        with self._diagnostics_lock:
            self._last_error_code = code

    def __enter__(self) -> "AndroidSnapshotIpcServer":
        return self

    def __exit__(self, _exc_type, _exc, _traceback) -> None:
        self.close()
