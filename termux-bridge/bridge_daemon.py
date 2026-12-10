#!/usr/bin/env python3
"""AAZ Guided Bridge Daemon (Termux / Python 3 stdlib only).

Menghubungkan aplikasi Android `org.agenticai.zero` dengan `aaz-opencode` dan
proxy lokal `freellmapi` (http://127.0.0.1:3001) melalui file IPC atomik di
`/storage/emulated/0/guided_bridge/`.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import json
import logging
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple


# ---------------------------------------------------------------------------
# Konstanta & Konfigurasi
# ---------------------------------------------------------------------------

DEFAULT_IPC_DIR = "/storage/emulated/0/guided_bridge"
DEFAULT_WORK_DIR = str(Path.home() / "tmp" / "guided_bridge")
DEFAULT_PROXY_URL = "http://127.0.0.1:3001"
DEFAULT_PROXY_HEALTH = "http://127.0.0.1:3001/health"
DEFAULT_PROXY_API_KEY = "sk-local-freellmapi"
DEFAULT_OPENCODE_BIN = "aaz-opencode"
DEFAULT_MODEL_ID = "openai/gpt-4o-mini"

MULTI_MAX_REVISIONS = int(os.environ.get("MULTI_MAX_REVISIONS", "2"))
PROCESSED_RETENTION_DAYS = int(os.environ.get("AAZ_PROCESSED_DAYS", "7"))
POLL_INTERVAL_SEC = float(os.environ.get("AAZ_POLL_INTERVAL", "1.0"))
OPENCODE_TIMEOUT_SEC = int(os.environ.get("AAZ_OPENCODE_TIMEOUT", "300"))
PROXY_BACKOFF_MIN_SEC = 1.0
PROXY_BACKOFF_MAX_SEC = 60.0
PROXY_STARTUP_WAIT_SEC = 15.0


@dataclasses.dataclass(frozen=True)
class BridgeConfig:
    ipc_dir: Path
    work_dir: Path
    proxy_url: str
    proxy_health_url: str
    proxy_dir: Path
    proxy_cmd: List[str]
    proxy_api_key: str
    opencode_bin: str
    model_id: str
    multi_max_revisions: int = MULTI_MAX_REVISIONS
    processed_retention_days: int = PROCESSED_RETENTION_DAYS
    poll_interval_sec: float = POLL_INTERVAL_SEC
    opencode_timeout_sec: int = OPENCODE_TIMEOUT_SEC

    @property
    def inbox_file(self) -> Path:
        return self.ipc_dir / "inbox_prompt.txt"

    @property
    def status_file(self) -> Path:
        return self.ipc_dir / "status.json"

    @property
    def events_file(self) -> Path:
        return self.ipc_dir / "events.jsonl"

    @property
    def response_file(self) -> Path:
        return self.ipc_dir / "response.md"

    @property
    def processed_dir(self) -> Path:
        return self.ipc_dir / "processed"

    @property
    def agents_dir(self) -> Path:
        return self.work_dir / "agents"

    @property
    def scripts_dir(self) -> Path:
        return self.work_dir / "scripts"

    @property
    def logs_dir(self) -> Path:
        return self.work_dir / "logs"

    @property
    def scratch_dir(self) -> Path:
        return self.work_dir / "workspace" / "scratch"

    @classmethod
    def from_env(cls) -> "BridgeConfig":
        ipc_dir = Path(os.environ.get("AAZ_IPC_DIR", DEFAULT_IPC_DIR)).expanduser()
        work_dir = Path(os.environ.get("AAZ_WORK_DIR", DEFAULT_WORK_DIR)).expanduser()
        proxy_url = os.environ.get("PROXY_URL", DEFAULT_PROXY_URL).rstrip("/")
        proxy_health = os.environ.get("PROXY_HEALTH", f"{proxy_url}/health")
        proxy_dir = Path(
            os.environ.get("AAZ_PROXY_DIR", str(Path.home() / "freellmapi"))
        ).expanduser()
        raw_proxy_cmd = os.environ.get("AAZ_PROXY_CMD", "npx tsx src/index.ts")
        proxy_cmd = shlex.split(raw_proxy_cmd) if raw_proxy_cmd.strip() else ["npx", "tsx", "src/index.ts"]
        api_key = (
            os.environ.get("AAZ_PROXY_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
            or DEFAULT_PROXY_API_KEY
        )
        opencode_bin = os.environ.get("AAZ_OPENCODE_BIN", DEFAULT_OPENCODE_BIN)
        model_id = os.environ.get("AAZ_MODEL_ID", DEFAULT_MODEL_ID)
        return cls(
            ipc_dir=ipc_dir,
            work_dir=work_dir,
            proxy_url=proxy_url,
            proxy_health_url=proxy_health,
            proxy_dir=proxy_dir,
            proxy_cmd=proxy_cmd,
            proxy_api_key=api_key,
            opencode_bin=opencode_bin,
            model_id=model_id,
        )


# ---------------------------------------------------------------------------
# Utilitas Keamanan, Redaksi Rahasia & Penulisan Atomik
# ---------------------------------------------------------------------------

_SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{8,}\b", re.IGNORECASE),
    re.compile(
        r'("?(?:api_?key|apiKey|authorization|token|secret|password)"?\s*[:=]\s*"?)([^"\s,}\']+)',
        re.IGNORECASE,
    ),
]


def utc_iso_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def redact_secrets(text: str, extra_secrets: Iterable[str] = ()) -> str:
    if not text:
        return text
    sanitized = text
    for secret in extra_secrets:
        if secret and len(secret) >= 4:
            sanitized = sanitized.replace(secret, "***REDACTED***")
    sanitized = _SECRET_PATTERNS[0].sub("***REDACTED***", sanitized)
    sanitized = _SECRET_PATTERNS[1].sub("Bearer ***REDACTED***", sanitized)
    sanitized = _SECRET_PATTERNS[2].sub(r"\1***REDACTED***", sanitized)
    return sanitized


class RedactingFormatter(logging.Formatter):
    def __init__(self, fmt: str, secrets: Sequence[str] = ()):
        super().__init__(fmt)
        self._secrets = list(secrets)

    def format(self, record: logging.LogRecord) -> str:
        rendered = super().format(record)
        return redact_secrets(rendered, self._secrets)


def atomic_write_text(path: Path, content: str) -> None:
    """Tulis file secara atomik melalui file .tmp lalu os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.{os.getpid()}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                # Sebagian FUSE Android (/storage/emulated/0) tidak mendukung fsync
                pass
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def summarize_prompt_80(prompt_text: str) -> str:
    single_line = " ".join(prompt_text.strip().split())
    if len(single_line) <= 80:
        return single_line
    return single_line[:77] + "..."


# ---------------------------------------------------------------------------
# IPC Store: status.json, events.jsonl, response.md, processed/
# ---------------------------------------------------------------------------

class BridgeIpcStore:
    def __init__(self, config: BridgeConfig, secrets: Sequence[str] = ()):
        self.config = config
        self._secrets = list(secrets)

    def ensure_directories(self) -> None:
        self.config.ipc_dir.mkdir(parents=True, exist_ok=True)
        self.config.processed_dir.mkdir(parents=True, exist_ok=True)
        self.config.work_dir.mkdir(parents=True, exist_ok=True)
        self.config.agents_dir.mkdir(parents=True, exist_ok=True)
        self.config.scripts_dir.mkdir(parents=True, exist_ok=True)
        self.config.logs_dir.mkdir(parents=True, exist_ok=True)
        self.config.scratch_dir.mkdir(parents=True, exist_ok=True)

    def write_status(
        self,
        status: str,
        mode: Optional[str],
        step: str,
        proxy_info: Dict[str, Any],
    ) -> None:
        doc = {
            "status": status,
            "ts": utc_iso_now(),
            "mode": mode,
            "step": redact_secrets(step, self._secrets),
            "proxy": {
                "url": self.config.proxy_url,
                "health_url": self.config.proxy_health_url,
                "healthy": bool(proxy_info.get("healthy", False)),
                "pid": proxy_info.get("pid"),
            },
        }
        atomic_write_json(self.config.status_file, doc)

    def append_event(
        self,
        event: str,
        mode: Optional[str] = None,
        detail: Optional[Dict[str, Any]] = None,
    ) -> None:
        entry: Dict[str, Any] = {
            "ts": utc_iso_now(),
            "event": event,
        }
        if mode is not None:
            entry["mode"] = mode
        if detail:
            entry["detail"] = detail
        line = redact_secrets(json.dumps(entry, ensure_ascii=False), self._secrets)
        self.config.events_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config.events_file, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(line + "\n")
            handle.flush()

    def write_response(
        self,
        prompt_text: str,
        mode: str,
        elapsed_sec: float,
        answer_text: Optional[str] = None,
        error_text: Optional[str] = None,
    ) -> None:
        summary = redact_secrets(summarize_prompt_80(prompt_text), self._secrets)
        lines = [
            "# Hasil",
            f"- Prompt: {summary}",
            f"- Mode: {mode}",
            f"- Waktu: {elapsed_sec:.1f} dtk",
            "",
        ]
        if error_text is not None:
            safe_err = redact_secrets(error_text.strip(), self._secrets) or "Terjadi galat yang tidak diketahui."
            lines.extend(["## Galat", safe_err])
        else:
            safe_ans = redact_secrets((answer_text or "").strip(), self._secrets) or "(Tidak ada keluaran teks dari agen.)"
            lines.extend(["## Jawaban", safe_ans])
        atomic_write_text(self.config.response_file, "\n".join(lines) + "\n")

    def archive_inbox(self, raw_content: str) -> Tuple[Path, str]:
        """Pindahkan inbox_prompt.txt ke processed/YYYYMMDD-HHMMSS-<hash6>.txt."""
        self.config.processed_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(raw_content.encode("utf-8")).hexdigest()
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
        base_name = f"{stamp}-{digest[:6]}"
        dest = self.config.processed_dir / f"{base_name}.txt"
        counter = 1
        while dest.exists():
            dest = self.config.processed_dir / f"{base_name}-{counter}.txt"
            counter += 1

        inbox = self.config.inbox_file
        try:
            shutil.move(str(inbox), str(dest))
        except OSError:
            atomic_write_text(dest, raw_content)
            try:
                inbox.unlink()
            except OSError:
                pass
        return dest, digest

    def cleanup_old_processed(self, now_epoch: Optional[float] = None) -> int:
        """Hapus file di processed/ yang lebih tua dari `processed_retention_days` hari."""
        if not self.config.processed_dir.exists():
            return 0
        now_ts = now_epoch if now_epoch is not None else time.time()
        cutoff = now_ts - (self.config.processed_retention_days * 86400)
        removed = 0
        for item in self.config.processed_dir.iterdir():
            if not item.is_file():
                continue
            try:
                if item.stat().st_mtime < cutoff:
                    item.unlink()
                    removed += 1
            except OSError:
                continue
        return removed


# ---------------------------------------------------------------------------
# Pengaturan Profil Agen (`agents/<role>/opencode.json`)
# ---------------------------------------------------------------------------

AGENT_ROLES = ("zero", "planner", "executor", "reviewer")


def build_default_opencode_config(config: BridgeConfig, role: str) -> Dict[str, Any]:
    """Bangun opencode.json yang valid untuk proxy openai-compatible di port 3001."""
    base_v1 = f"{config.proxy_url}/v1"
    return {
        "$schema": "https://opencode.ai/config.json",
        "role": role,
        "provider": {
            "freellmapi": {
                "npm": "@ai-sdk/openai-compatible",
                "name": "freellmapi-local",
                "options": {
                    "baseURL": base_v1,
                    "apiKey": config.proxy_api_key,
                },
                "settings": {
                    "baseURL": base_v1,
                    "apiKey": config.proxy_api_key,
                },
                "models": {
                    config.model_id.split("/", 1)[-1]: {
                        "name": config.model_id.split("/", 1)[-1],
                    }
                },
            }
        },
        "model": f"freellmapi/{config.model_id.split('/', 1)[-1]}",
    }


def ensure_agent_configs(config: BridgeConfig) -> None:
    """Pastikan setiap profil agents/<role>/opencode.json memiliki URL :3001 dan apiKey."""
    for role in AGENT_ROLES:
        role_dir = config.agents_dir / role
        role_dir.mkdir(parents=True, exist_ok=True)
        cfg_file = role_dir / "opencode.json"
        if not cfg_file.exists():
            atomic_write_json(cfg_file, build_default_opencode_config(config, role))
            continue

        # Jika file sudah ada, pastikan options.apiKey & settings.apiKey terisi
        try:
            existing = json.loads(cfg_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            atomic_write_json(cfg_file, build_default_opencode_config(config, role))
            continue

        changed = False
        providers = existing.get("provider")
        if isinstance(providers, dict):
            for prov in providers.values():
                if not isinstance(prov, dict):
                    continue
                for section in ("options", "settings"):
                    sec_obj = prov.get(section)
                    if isinstance(sec_obj, dict):
                        if not sec_obj.get("apiKey"):
                            sec_obj["apiKey"] = config.proxy_api_key
                            changed = True
                        if sec_obj.get("baseURL") == "http://127.0.0.1:3000/v1":
                            sec_obj["baseURL"] = f"{config.proxy_url}/v1"
                            changed = True
        if changed:
            atomic_write_json(cfg_file, existing)


# ---------------------------------------------------------------------------
# ProxyManager (port 3001, start_new_session=True, backoff eksponensial)
# ---------------------------------------------------------------------------

class ProxyManager:
    def __init__(
        self,
        config: BridgeConfig,
        logger: logging.Logger,
        sleep_fn: Callable[[float], None] = time.sleep,
    ):
        self.config = config
        self.logger = logger
        self._sleep = sleep_fn
        self._proc: Optional[subprocess.Popen[bytes]] = None
        self._log_handle: Optional[Any] = None
        self._backoff_sec = PROXY_BACKOFF_MIN_SEC
        self._managed_by_daemon = False

    def healthy(self, timeout_sec: float = 2.0) -> bool:
        req = urllib.request.Request(self.config.proxy_health_url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                return 200 <= resp.status < 300
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, TimeoutError):
            return False

    def status_snapshot(self) -> Dict[str, Any]:
        pid = self._proc.pid if (self._proc is not None and self._proc.poll() is None) else None
        return {
            "healthy": self.healthy(timeout_sec=1.5),
            "pid": pid,
            "managed": self._managed_by_daemon,
        }

    def _spawn_proxy(self) -> None:
        self._close_log_handle()
        self.config.logs_dir.mkdir(parents=True, exist_ok=True)
        proxy_log_path = self.config.logs_dir / "freellmapi_proxy.log"
        self._log_handle = open(proxy_log_path, "ab")

        env = os.environ.copy()
        env.setdefault("PORT", "3001")
        env.setdefault("HOST", "127.0.0.1")
        cwd = str(self.config.proxy_dir) if self.config.proxy_dir.is_dir() else str(self.config.work_dir)

        self.logger.info("Menjalankan proxy freellmapi: %s (cwd=%s)", self.config.proxy_cmd, cwd)
        self._proc = subprocess.Popen(
            self.config.proxy_cmd,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=self._log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        self._managed_by_daemon = True

    def ensure_running(
        self,
        stop_requested: Callable[[], bool],
        on_starting: Optional[Callable[[], None]] = None,
    ) -> bool:
        """Pastikan proxy sehat; mulai ulang dengan backoff eksponensial (1..60 dtk) bila perlu."""
        if self.healthy():
            self._backoff_sec = PROXY_BACKOFF_MIN_SEC
            return True

        while not stop_requested():
            if on_starting is not None:
                on_starting()

            if self._proc is None or self._proc.poll() is not None:
                try:
                    self._spawn_proxy()
                except OSError as exc:
                    self.logger.error("Gagal memulai proses proxy: %s", exc)
                    self._proc = None

            deadline = time.monotonic() + PROXY_STARTUP_WAIT_SEC
            while time.monotonic() < deadline and not stop_requested():
                if self.healthy():
                    self._backoff_sec = PROXY_BACKOFF_MIN_SEC
                    self.logger.info("Proxy sehat di %s", self.config.proxy_health_url)
                    return True
                if self._proc is not None and self._proc.poll() is not None:
                    self.logger.warning("Proses proxy keluar dini dengan kode %s", self._proc.returncode)
                    break
                self._sleep(0.5)

            if stop_requested():
                return False

            wait_time = min(self._backoff_sec, PROXY_BACKOFF_MAX_SEC)
            self.logger.warning(
                "Proxy belum sehat, mencoba ulang dalam %.1f detik (backoff).",
                wait_time,
            )
            self._terminate_child_proc()
            self._interruptible_sleep(wait_time, stop_requested)
            self._backoff_sec = min(self._backoff_sec * 2.0, PROXY_BACKOFF_MAX_SEC)

        return False

    def _interruptible_sleep(self, seconds: float, stop_requested: Callable[[], bool]) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end and not stop_requested():
            self._sleep(min(0.5, max(0.05, end - time.monotonic())))

    def _terminate_child_proc(self, grace_sec: float = 5.0) -> None:
        proc = self._proc
        if proc is None:
            self._close_log_handle()
            return

        if proc.poll() is None:
            try:
                pgid = os.getpgid(proc.pid)
                os.killpg(pgid, signal.SIGTERM)
            except OSError:
                try:
                    proc.terminate()
                except OSError:
                    pass

            deadline = time.monotonic() + grace_sec
            while proc.poll() is None and time.monotonic() < deadline:
                time.sleep(0.1)

            if proc.poll() is None:
                try:
                    pgid = os.getpgid(proc.pid)
                    os.killpg(pgid, signal.SIGKILL)
                except OSError:
                    try:
                        proc.kill()
                    except OSError:
                        pass
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    pass

        self._proc = None
        self._close_log_handle()

    def _close_log_handle(self) -> None:
        if self._log_handle is not None:
            try:
                self._log_handle.close()
            except OSError:
                pass
            self._log_handle = None

    def stop(self) -> None:
        if self._managed_by_daemon:
            self.logger.info("Menghentikan grup proses proxy...")
            self._terminate_child_proc()
            self._managed_by_daemon = False


# ---------------------------------------------------------------------------
# Runner `aaz-opencode` & Parser JSON Lines yang Aman
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class OpencodeRunResult:
    returncode: int
    text: str
    bad_lines: int
    events_count: int
    stderr_summary: str
    cancelled: bool = False
    timed_out: bool = False


def parse_opencode_jsonl(raw_stdout: str) -> Tuple[str, int, int, List[str]]:
    """Parse keluaran `--format json` menjadi teks gabungan secara aman.

    Mengembalikan `(text, bad_lines, events_count, error_events)`.
    Baris non-JSON / rusak dihitung sebagai `bad_lines` tanpa melempar eksepsi.
    """
    text_parts: List[str] = []
    error_events: List[str] = []
    bad_lines = 0
    events_count = 0

    for raw_line in raw_stdout.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            bad_lines += 1
            continue

        if not isinstance(obj, dict):
            bad_lines += 1
            continue

        events_count += 1
        evt_type = obj.get("type")
        if evt_type == "text":
            part = obj.get("part")
            if isinstance(part, dict):
                chunk = part.get("text")
                if isinstance(chunk, str) and chunk:
                    text_parts.append(chunk)
            elif isinstance(obj.get("text"), str) and obj["text"]:
                text_parts.append(obj["text"])
        elif evt_type == "error":
            err = obj.get("error") or obj.get("message") or obj.get("part")
            if isinstance(err, dict):
                msg = err.get("message") or err.get("text") or json.dumps(err, ensure_ascii=False)
            else:
                msg = str(err) if err is not None else "Unknown opencode error event"
            error_events.append(msg)

    joined = "".join(text_parts).strip()
    return joined, bad_lines, events_count, error_events


class OpencodeRunner:
    def __init__(self, config: BridgeConfig, logger: logging.Logger):
        self.config = config
        self.logger = logger
        self._active_proc: Optional[subprocess.Popen[str]] = None

    def terminate_active(self) -> None:
        proc = self._active_proc
        if proc is None or proc.poll() is not None:
            return
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except OSError:
            try:
                proc.terminate()
            except OSError:
                pass

    def run(
        self,
        role: str,
        prompt: str,
        stop_requested: Callable[[], bool],
        timeout_sec: Optional[int] = None,
    ) -> OpencodeRunResult:
        agent_dir = self.config.agents_dir / role
        agent_cfg = agent_dir / "opencode.json"
        env = os.environ.copy()
        env["OPENCODE_CONFIG"] = str(agent_cfg)
        env["OPENAI_API_KEY"] = self.config.proxy_api_key
        env["OPENAI_BASE_URL"] = f"{self.config.proxy_url}/v1"

        cmd = [self.config.opencode_bin, "run", "--format", "json", prompt]
        effective_timeout = timeout_sec or self.config.opencode_timeout_sec

        self.logger.info("Menjalankan agen role=%s dengan aaz-opencode run --format json", role)
        proc = subprocess.Popen(
            cmd,
            cwd=str(self.config.work_dir),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            start_new_session=True,
        )
        self._active_proc = proc

        deadline = time.monotonic() + effective_timeout
        stdout_data = ""
        stderr_data = ""
        cancelled = False
        timed_out = False

        try:
            while True:
                if stop_requested():
                    cancelled = True
                    self._kill_group(proc)
                    break
                if time.monotonic() >= deadline:
                    timed_out = True
                    self._kill_group(proc)
                    break
                try:
                    stdout_data, stderr_data = proc.communicate(timeout=0.5)
                    break
                except subprocess.TimeoutExpired:
                    continue

            if cancelled or timed_out:
                try:
                    rem_out, rem_err = proc.communicate(timeout=2.0)
                    stdout_data = (stdout_data or "") + (rem_out or "")
                    stderr_data = (stderr_data or "") + (rem_err or "")
                except subprocess.TimeoutExpired:
                    pass
        finally:
            self._active_proc = None

        text, bad_lines, events_count, error_events = parse_opencode_jsonl(stdout_data)
        if bad_lines > 0:
            self.logger.warning(
                "Parser JSONL role=%s melewati %d bad_lines dari stdout.",
                role,
                bad_lines,
            )

        err_summary = stderr_data.strip()
        if error_events:
            combined_events = "; ".join(error_events)
            err_summary = f"{combined_events} | {err_summary}".strip(" |")

        return OpencodeRunResult(
            returncode=proc.returncode if proc.returncode is not None else -1,
            text=text,
            bad_lines=bad_lines,
            events_count=events_count,
            stderr_summary=redact_secrets(err_summary, [self.config.proxy_api_key]),
            cancelled=cancelled,
            timed_out=timed_out,
        )

    @staticmethod
    def _kill_group(proc: subprocess.Popen[str]) -> None:
        if proc.poll() is not None:
            return
        try:
            pgid = os.getpgid(proc.pid)
            os.killpg(pgid, signal.SIGTERM)
            time.sleep(0.3)
            if proc.poll() is None:
                os.killpg(pgid, signal.SIGKILL)
        except OSError:
            try:
                proc.kill()
            except OSError:
                pass


# ---------------------------------------------------------------------------
# Parser & Orkestrator Zero-Agent / Multi-Agent
# ---------------------------------------------------------------------------

def extract_json_payload(raw_text: str) -> Optional[Any]:
    """Ekstrak JSON valid dari teks keluaran agen (mendukung code fence markdown)."""
    cleaned = raw_text.strip()
    if not cleaned:
        return None

    # Coba parse langsung
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Coba ambil dari blok ```json ... ``` atau ``` ... ```
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    if fence_match:
        candidate = fence_match.group(1).strip()
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

    # Coba cari substring '{...}' atau '[...]' terluar
    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        start = cleaned.find(open_ch)
        end = cleaned.rfind(close_ch)
        if start != -1 and end > start:
            candidate = cleaned[start : end + 1]
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                continue
    return None


@dataclasses.dataclass
class PlannedStep:
    step_id: int
    title: str
    instruction: str


def parse_planner_steps(raw_text: str) -> Optional[List[PlannedStep]]:
    """Dukung array JSON `[...]` maupun objek `{"steps": [...]}`."""
    parsed = extract_json_payload(raw_text)
    if parsed is None:
        return None

    if isinstance(parsed, dict):
        items = parsed.get("steps")
    elif isinstance(parsed, list):
        items = parsed
    else:
        return None

    if not isinstance(items, list) or not items:
        return None

    steps: List[PlannedStep] = []
    for idx, item in enumerate(items, start=1):
        if isinstance(item, str) and item.strip():
            steps.append(PlannedStep(step_id=idx, title=f"Langkah {idx}", instruction=item.strip()))
        elif isinstance(item, dict):
            raw_id = item.get("id", idx)
            try:
                step_id = int(raw_id)
            except (TypeError, ValueError):
                step_id = idx
            title = str(item.get("title") or item.get("name") or f"Langkah {step_id}").strip()
            instruction = str(
                item.get("instruction") or item.get("task") or item.get("description") or title
            ).strip()
            if instruction:
                steps.append(PlannedStep(step_id=step_id, title=title, instruction=instruction))

    return steps or None


@dataclasses.dataclass
class ReviewVerdict:
    approved: bool
    feedback: str
    revise_steps: List[int]
    final_answer: str


def parse_reviewer_verdict(raw_text: str, fallback_answer: str) -> ReviewVerdict:
    parsed = extract_json_payload(raw_text)
    if isinstance(parsed, dict):
        approved = bool(parsed.get("approved", False))
        feedback = str(parsed.get("feedback") or "").strip()
        raw_revise = parsed.get("revise_steps") or []
        revise_steps: List[int] = []
        if isinstance(raw_revise, list):
            for entry in raw_revise:
                try:
                    revise_steps.append(int(entry))
                except (TypeError, ValueError):
                    continue
        final_answer = str(parsed.get("final_answer") or "").strip() or fallback_answer
        return ReviewVerdict(
            approved=approved,
            feedback=feedback,
            revise_steps=revise_steps,
            final_answer=final_answer,
        )

    upper = raw_text.upper()
    approved = "APPROVED" in upper and "REVISE" not in upper and "REJECT" not in upper
    return ReviewVerdict(
        approved=approved,
        feedback=raw_text.strip(),
        revise_steps=[],
        final_answer=raw_text.strip() or fallback_answer,
    )


def parse_inbox_command(raw_text: str) -> Tuple[str, str, Optional[str]]:
    """Tentukan mode ('zero' | 'multi'), prompt bersih, dan target opsional."""
    lines = raw_text.strip().splitlines()
    target_hint: Optional[str] = None
    body_lines: List[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped.lower().startswith("target:") and target_hint is None:
            candidate = stripped.split(":", 1)[1].strip()
            if candidate:
                target_hint = candidate
                continue
        body_lines.append(line)

    cleaned_body = "\n".join(body_lines).strip()
    if cleaned_body.startswith("/multi "):
        return "multi", cleaned_body[len("/multi ") :].strip(), target_hint
    if cleaned_body == "/multi":
        return "multi", "", target_hint
    return "zero", cleaned_body, target_hint


# ---------------------------------------------------------------------------
# Daemon Utama (`GuidedBridgeDaemon`)
# ---------------------------------------------------------------------------

class GuidedBridgeDaemon:
    def __init__(
        self,
        config: BridgeConfig,
        logger: logging.Logger,
        proxy_manager: Optional[ProxyManager] = None,
        runner: Optional[OpencodeRunner] = None,
    ):
        self.config = config
        self.logger = logger
        self.ipc = BridgeIpcStore(config, secrets=[config.proxy_api_key])
        self.proxy = proxy_manager or ProxyManager(config, logger)
        self.runner = runner or OpencodeRunner(config, logger)
        self._stop_requested = False
        self._busy = False
        self._active_prompt: Optional[str] = None
        self._active_mode: Optional[str] = None
        self._active_start_mono: float = 0.0
        self._last_prompt_hash: Optional[str] = None
        self._last_cleanup_mono: float = 0.0

    def request_stop(self, signum: int) -> None:
        if self._stop_requested:
            return
        sig_name = signal.Signals(signum).name if signum in signal.Signals._value2member_map_ else str(signum)
        self.logger.info("Menerima sinyal %s, menyiapkan penghentian bersih...", sig_name)
        self._stop_requested = True
        self.runner.terminate_active()

    def is_stop_requested(self) -> bool:
        return self._stop_requested

    def _update_status(self, status: str, mode: Optional[str], step: str) -> None:
        self.ipc.write_status(
            status=status,
            mode=mode,
            step=step,
            proxy_info=self.proxy.status_snapshot(),
        )

    def _build_augmented_prompt(self, prompt: str, target_hint: Optional[str]) -> str:
        if not target_hint:
            return prompt
        return f"{prompt}\n\n[Target berkas referensi: {target_hint}]"

    def _run_zero_agent(self, prompt: str, mode_label: str = "zero") -> Tuple[bool, str]:
        self._update_status("busy", mode_label, "zero_agent")
        self.ipc.append_event("zero_agent_started", mode=mode_label)
        res = self.runner.run(
            role="zero",
            prompt=prompt,
            stop_requested=self.is_stop_requested,
        )
        if res.cancelled:
            return False, "Eksekusi dibatalkan oleh sinyal penghentian daemon."
        if res.timed_out:
            return False, f"Waktu eksekusi agen habis ({self.config.opencode_timeout_sec} dtk)."
        if res.returncode != 0 and not res.text:
            err = res.stderr_summary or f"aaz-opencode keluar dengan kode {res.returncode}"
            return False, err
        if not res.text:
            return False, res.stderr_summary or "Agen zero tidak mengembalikan teks jawaban."
        return True, res.text

    def _run_multi_agent(self, goal_prompt: str, run_id: str) -> Tuple[bool, str]:
        scratch_run_dir = self.config.scratch_dir / run_id
        scratch_run_dir.mkdir(parents=True, exist_ok=True)

        # 1. Tahap Planner
        self._update_status("busy", "multi", "planner")
        self.ipc.append_event("multi_planner_started", mode="multi", detail={"run_id": run_id})
        planner_prompt = (
            "Anda adalah agent planner. Pecah tujuan berikut menjadi daftar langkah kerja terstruktur "
            "dalam format JSON murni tanpa teks tambahan: "
            '{"steps": [{"id": 1, "title": "...", "instruction": "..."}]}.\n\n'
            f"Tujuan:\n{goal_prompt}"
        )
        plan_res = self.runner.run(
            role="planner",
            prompt=planner_prompt,
            stop_requested=self.is_stop_requested,
        )
        if plan_res.cancelled:
            return False, "Eksekusi planner dibatalkan oleh sinyal penghentian daemon."

        steps = parse_planner_steps(plan_res.text) if plan_res.text else None
        if not steps:
            self.logger.warning("Planner gagal menghasilkan JSON valid; fallback ke zero-agent.")
            self.ipc.append_event(
                "planner_fallback_to_zero",
                mode="multi",
                detail={"reason": "invalid_or_empty_planner_json", "bad_lines": plan_res.bad_lines},
            )
            return self._run_zero_agent(goal_prompt, mode_label="multi")

        atomic_write_json(
            scratch_run_dir / "plan.json",
            {"steps": [dataclasses.asdict(s) for s in steps]},
        )

        # 2. Tahap Executor berurutan dengan konteks langkah sebelumnya di workspace/scratch/
        step_outputs: Dict[int, str] = {}
        for idx, step in enumerate(steps, start=1):
            if self.is_stop_requested():
                return False, "Eksekusi langkah dibatalkan oleh sinyal penghentian daemon."
            self._update_status("busy", "multi", f"executor_step_{idx}/{len(steps)}")
            self.ipc.append_event(
                "multi_executor_step_started",
                mode="multi",
                detail={"step_id": step.step_id, "title": step.title},
            )
            prev_context = self._format_previous_context(steps, step_outputs)
            exec_prompt = (
                f"Tujuan keseluruhan:\n{goal_prompt}\n\n"
                f"Direktori catatan sementara: {scratch_run_dir}\n"
                f"Konteks langkah sebelumnya:\n{prev_context}\n\n"
                f"Jalankan Langkah {step.step_id} ({step.title}):\n{step.instruction}"
            )
            exec_res = self.runner.run(
                role="executor",
                prompt=exec_prompt,
                stop_requested=self.is_stop_requested,
            )
            if exec_res.cancelled:
                return False, "Eksekusi langkah dibatalkan oleh sinyal penghentian daemon."
            if exec_res.timed_out:
                return False, f"Langkah {step.step_id} melebihi batas waktu."
            if exec_res.returncode != 0 and not exec_res.text:
                return False, exec_res.stderr_summary or f"Executor gagal pada langkah {step.step_id}."

            step_text = exec_res.text or "(Selesai tanpa keluaran teks)"
            step_outputs[step.step_id] = step_text
            atomic_write_text(scratch_run_dir / f"step_{step.step_id}.md", step_text + "\n")

        # 3. Tahap Reviewer dengan maksimal MULTI_MAX_REVISIONS revisi
        max_rev = max(0, self.config.multi_max_revisions)
        for revision in range(max_rev + 1):
            if self.is_stop_requested():
                return False, "Tinjauan dibatalkan oleh sinyal penghentian daemon."

            self._update_status("busy", "multi", f"reviewer_round_{revision}")
            combined_draft = self._format_previous_context(steps, step_outputs)
            reviewer_prompt = (
                "Anda adalah agent reviewer. Tinjau apakah hasil langkah-langkah di bawah sudah "
                "menjawab tujuan dengan akurat dan lengkap. Balas dalam JSON murni:\n"
                '{"approved": true/false, "feedback": "...", "revise_steps": [1], "final_answer": "..."}\n\n'
                f"Tujuan:\n{goal_prompt}\n\n"
                f"Hasil sementara:\n{combined_draft}"
            )
            rev_res = self.runner.run(
                role="reviewer",
                prompt=reviewer_prompt,
                stop_requested=self.is_stop_requested,
            )
            if rev_res.cancelled:
                return False, "Tinjauan reviewer dibatalkan oleh sinyal penghentian daemon."

            verdict = parse_reviewer_verdict(rev_res.text, fallback_answer=combined_draft)
            atomic_write_text(
                scratch_run_dir / f"review_{revision}.md",
                rev_res.text or combined_draft,
            )

            if verdict.approved or revision >= max_rev:
                self.ipc.append_event(
                    "multi_review_completed",
                    mode="multi",
                    detail={"revision": revision, "approved": verdict.approved},
                )
                return True, verdict.final_answer

            # Revisi ditolak dan kuota revisi masih tersedia
            target_ids = [sid for sid in verdict.revise_steps if sid in step_outputs]
            if not target_ids:
                target_ids = [steps[-1].step_id]

            self.ipc.append_event(
                "multi_revision_requested",
                mode="multi",
                detail={"revision": revision + 1, "revise_steps": target_ids},
            )
            for step in steps:
                if step.step_id not in target_ids:
                    continue
                if self.is_stop_requested():
                    return False, "Revisi dibatalkan oleh sinyal penghentian daemon."
                self._update_status("busy", "multi", f"revise_{revision + 1}_step_{step.step_id}")
                revise_prompt = (
                    f"Tujuan:\n{goal_prompt}\n\n"
                    f"Perbaiki Langkah {step.step_id} ({step.title}) berdasarkan masukan reviewer:\n"
                    f"{verdict.feedback}\n\n"
                    f"Hasil sebelumnya:\n{step_outputs.get(step.step_id, '')}"
                )
                fix_res = self.runner.run(
                    role="executor",
                    prompt=revise_prompt,
                    stop_requested=self.is_stop_requested,
                )
                if fix_res.cancelled:
                    return False, "Revisi executor dibatalkan oleh sinyal penghentian daemon."
                if fix_res.text:
                    step_outputs[step.step_id] = fix_res.text
                    atomic_write_text(scratch_run_dir / f"step_{step.step_id}_rev{revision + 1}.md", fix_res.text + "\n")

        return True, self._format_previous_context(steps, step_outputs)

    @staticmethod
    def _format_previous_context(steps: Sequence[PlannedStep], outputs: Dict[int, str]) -> str:
        blocks: List[str] = []
        for step in steps:
            if step.step_id in outputs:
                blocks.append(f"### Langkah {step.step_id}: {step.title}\n{outputs[step.step_id]}")
        return "\n\n".join(blocks) if blocks else "(Belum ada hasil langkah sebelumnya)"

    def process_once(self) -> bool:
        """Periksa inbox_prompt.txt sekali. Mengembalikan True jika ada prompt diproses."""
        now_mono = time.monotonic()
        if now_mono - self._last_cleanup_mono >= 3600.0:
            removed = self.ipc.cleanup_old_processed()
            if removed > 0:
                self.logger.info("Membersihkan %d berkas lama di processed/ (> %d hari).", removed, self.config.processed_retention_days)
            self._last_cleanup_mono = now_mono

        inbox = self.config.inbox_file
        if not inbox.exists() or not inbox.is_file():
            return False

        try:
            raw_text = inbox.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            self.logger.error("Gagal membaca inbox_prompt.txt: %s", exc)
            return False

        if not raw_text.strip():
            # Abaikan file kosong atau hanya spasi
            return False

        archived_path, digest = self.ipc.archive_inbox(raw_text)
        if digest == self._last_prompt_hash:
            self.logger.info("Melewati prompt duplikat berturut-turut (%s).", archived_path.name)
            self.ipc.append_event(
                "duplicate_prompt_skipped",
                detail={"archived": archived_path.name, "hash6": digest[:6]},
            )
            return False

        self._last_prompt_hash = digest
        mode, clean_prompt, target_hint = parse_inbox_command(raw_text)
        if not clean_prompt:
            self.ipc.write_response(
                prompt_text=raw_text,
                mode=mode,
                elapsed_sec=0.0,
                error_text="Perintah kosong setelah awalan mode.",
            )
            self._update_status("error", mode, "empty_prompt")
            return True

        self._busy = True
        self._active_prompt = clean_prompt
        self._active_mode = mode
        self._active_start_mono = time.monotonic()

        self.ipc.append_event(
            "prompt_received",
            mode=mode,
            detail={
                "archived": archived_path.name,
                "target": target_hint,
                "prompt_summary": summarize_prompt_80(clean_prompt),
            },
        )

        try:
            proxy_ok = self.proxy.ensure_running(
                stop_requested=self.is_stop_requested,
                on_starting=lambda: self._update_status("starting_proxy", mode, "starting_proxy"),
            )
            if not proxy_ok:
                elapsed = time.monotonic() - self._active_start_mono
                err_msg = "Dibatalkan saat menunggu kesiapan proxy." if self._stop_requested else "Proxy freellmapi gagal siap."
                self.ipc.write_response(clean_prompt, mode, elapsed, error_text=err_msg)
                self._update_status("idle" if self._stop_requested else "error", mode, "proxy_unavailable")
                return True

            augmented = self._build_augmented_prompt(clean_prompt, target_hint)
            run_id = archived_path.stem
            if mode == "multi":
                ok, output = self._run_multi_agent(augmented, run_id=run_id)
            else:
                ok, output = self._run_zero_agent(augmented, mode_label="zero")

            elapsed = time.monotonic() - self._active_start_mono
            if ok:
                self.ipc.write_response(clean_prompt, mode, elapsed, answer_text=output)
                self._update_status("done", mode, "completed")
                self.ipc.append_event(
                    "prompt_completed",
                    mode=mode,
                    detail={"elapsed_sec": round(elapsed, 2)},
                )
            else:
                self.ipc.write_response(clean_prompt, mode, elapsed, error_text=output)
                final_status = "idle" if self._stop_requested else "error"
                self._update_status(final_status, mode, "cancelled" if self._stop_requested else "failed")
                self.ipc.append_event(
                    "prompt_failed",
                    mode=mode,
                    detail={"elapsed_sec": round(elapsed, 2), "error": output[:200]},
                )
        except Exception as exc:
            elapsed = time.monotonic() - self._active_start_mono
            err_msg = redact_secrets(f"Galat tak terduga: {exc}", [self.config.proxy_api_key])
            self.logger.exception("Galat memproses prompt: %s", err_msg)
            self.ipc.write_response(clean_prompt, mode, elapsed, error_text=err_msg)
            self._update_status("error", mode, "exception")
            self.ipc.append_event("daemon_exception", mode=mode, detail={"error": err_msg})
        finally:
            self._busy = False
            self._active_prompt = None
            self._active_mode = None

        return True

    def handle_shutdown_cleanup(self) -> None:
        if self._busy and self._active_prompt is not None:
            elapsed = max(0.0, time.monotonic() - self._active_start_mono)
            self.ipc.write_response(
                prompt_text=self._active_prompt,
                mode=self._active_mode or "zero",
                elapsed_sec=elapsed,
                error_text="Eksekusi dibatalkan karena bridge_daemon dihentikan (SIGTERM/SIGINT).",
            )
            self.ipc.append_event("daemon_interrupted_while_busy", mode=self._active_mode)
        self._update_status("idle", None, "stopped")
        self.proxy.stop()

    def run_forever(self) -> int:
        self.ipc.ensure_directories()
        ensure_agent_configs(self.config)
        self.ipc.cleanup_old_processed()
        self._last_cleanup_mono = time.monotonic()

        self._update_status("idle", None, "ready")
        self.ipc.append_event("daemon_started", detail={"proxy_health": self.config.proxy_health_url})

        while not self._stop_requested:
            try:
                self.process_once()
            except Exception as exc:
                self.logger.error("Kesalahan loop watcher: %s", exc)
            if not self._stop_requested:
                time.sleep(self.config.poll_interval_sec)

        self.handle_shutdown_cleanup()
        self.ipc.append_event("daemon_stopped")
        return 0


def setup_logger(config: BridgeConfig) -> logging.Logger:
    config.logs_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("aaz.bridge_daemon")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    formatter = RedactingFormatter(
        fmt="%(asctime)s [%(levelname)s] %(message)s",
        secrets=[config.proxy_api_key],
    )
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    file_handler = logging.FileHandler(config.logs_dir / "bridge_daemon.log", encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    return logger


def main() -> int:
    config = BridgeConfig.from_env()
    logger = setup_logger(config)
    daemon = GuidedBridgeDaemon(config=config, logger=logger)

    def _on_signal(signum: int, _frame: Any) -> None:
        daemon.request_stop(signum)

    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)

    return daemon.run_forever()


if __name__ == "__main__":
    raise SystemExit(main())
