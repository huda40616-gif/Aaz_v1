#!/usr/bin/env python3
"""Backend orkestrasi Python 3 untuk Agentic AI studio.

Menangani eksekusi mode Zero agent dan Multi agent, parsing rencana JSON aman,
pelacakan waktu per agen dan total proses di memori, serta streaming kejadian
NDJSON ke lapisan UI Java melalui HTTP localhost.

Catatan desain: tidak ada penyimpanan persisten (file/DB); seluruh state sesi
hidup di memori selama proses berjalan.
"""

from __future__ import annotations

import dataclasses
import http.server
import json
import os
import secrets
import socketserver
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Kesalahan & Terjemahan Bahasa Indonesia
# ---------------------------------------------------------------------------

class StudioExecutionError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def translate_error_to_indonesian(err: BaseException) -> Tuple[str, str]:
    if isinstance(err, StudioExecutionError):
        return err.code, err.message

    text = str(err).lower()
    if "abort" in text or "cancel" in text or "dihentikan" in text:
        return "aborted", "Dihentikan oleh pengguna."
    if "not_granted" in text or "401" in text or "403" in text or "permission" in text or "unauthorized" in text:
        return "not_granted", "Izin belum diberikan untuk mengakses layanan AI."
    if "rate_limited" in text or "429" in text or "rate limit" in text:
        return "rate_limited", "Terlalu banyak permintaan. Silakan coba beberapa saat lagi."
    if "unavailable" in text or "belum tersedia" in text or "connection refused" in text:
        return "service_unavailable", "Layanan AI belum tersedia."
    detail = str(err).strip()
    return "error", f"Kesalahan layanan AI: {detail}" if detail else "Gagal memproses permintaan AI."


# ---------------------------------------------------------------------------
# Model Data In-Memory
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class AgentProfile:
    agent_id: str
    name: str
    role: str
    active: bool = True


@dataclasses.dataclass
class PlannedStep:
    agent: AgentProfile
    task: str


@dataclasses.dataclass
class RunSession:
    run_id: str
    cancel_event: threading.Event
    started_mono: float


# ---------------------------------------------------------------------------
# Parser Rencana JSON Aman (Maksimal 5 Langkah, Filter Agen Aktif)
# ---------------------------------------------------------------------------

def parse_plan_steps(raw_text: str, active_agents: List[AgentProfile]) -> List[PlannedStep]:
    """Parse balasan JSON rencana secara aman.

    1. Bersihkan blok ```json / ```
    2. Cari kurung kurawal pertama dan terakhir
    3. Parse JSON di dalam try/except
    4. Buang langkah yang nama agennya tidak aktif atau tidak ada (maks 5 langkah)
    """
    if not raw_text or not isinstance(raw_text, str):
        return []

    cleaned = raw_text.replace("```json", "").replace("```JSON", "").replace("```", "").strip()
    first_brace = cleaned.find("{")
    last_brace = cleaned.rfind("}")
    if first_brace == -1 or last_brace == -1 or last_brace <= first_brace:
        return []

    json_slice = cleaned[first_brace : last_brace + 1]
    try:
        parsed = json.loads(json_slice)
    except (json.JSONDecodeError, TypeError, ValueError):
        return []

    if not isinstance(parsed, dict) or not isinstance(parsed.get("steps"), list):
        return []

    active_by_lower: Dict[str, AgentProfile] = {
        ag.name.strip().lower(): ag for ag in active_agents if ag.active and ag.name.strip()
    }

    valid_steps: List[PlannedStep] = []
    for raw_step in parsed["steps"]:
        if len(valid_steps) >= 5:
            break
        if not isinstance(raw_step, dict):
            continue
        raw_agent = raw_step.get("agent")
        raw_task = raw_step.get("task")
        if not isinstance(raw_agent, str) or not isinstance(raw_task, str):
            continue
        agent_name = raw_agent.strip()
        task_text = raw_task.strip()
        if not agent_name or not task_text:
            continue

        matched = active_by_lower.get(agent_name.lower())
        if matched is None:
            continue

        valid_steps.append(PlannedStep(agent=matched, task=task_text))

    return valid_steps


# ---------------------------------------------------------------------------
# Adaptor Layanan Model AI (OpenAI-compatible / Gemini REST via Env)
# ---------------------------------------------------------------------------

class ModelServiceClient:
    """Memanggil layanan AI melalui REST streaming tanpa dependensi eksternal."""

    def __init__(self, timeout_sec: float = 90.0):
        self.timeout_sec = timeout_sec

    def check_availability(self) -> Tuple[bool, str, str]:
        """Kembalikan (tersedia, kode, pesan)."""
        base_url = (
            os.environ.get("AI_BASE_URL")
            or os.environ.get("OPENAI_BASE_URL")
            or ""
        ).strip().rstrip("/")
        api_key = (
            os.environ.get("AI_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
            or os.environ.get("GEMINI_API_KEY")
            or ""
        ).strip()

        if base_url or api_key:
            return True, "ok", "Layanan AI siap."
        return (
            False,
            "service_unavailable",
            "Layanan AI belum tersedia (atur OPENAI_BASE_URL / OPENAI_API_KEY / GEMINI_API_KEY).",
        )

    def call_model(
        self,
        prompt_text: str,
        cancel_event: threading.Event,
        on_text: Optional[Callable[[str], None]] = None,
    ) -> str:
        if cancel_event.is_set():
            raise StudioExecutionError("aborted", "Dihentikan oleh pengguna.")

        gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
        base_url = (
            os.environ.get("AI_BASE_URL")
            or os.environ.get("OPENAI_BASE_URL")
            or ("https://api.openai.com/v1" if os.environ.get("OPENAI_API_KEY", "").strip() else "")
        ).strip().rstrip("/")
        api_key = (
            os.environ.get("AI_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
            or ""
        ).strip()

        if base_url:
            return self._call_openai_compatible(
                base_url=base_url,
                api_key=api_key,
                prompt_text=prompt_text,
                cancel_event=cancel_event,
                on_text=on_text,
            )
        if gemini_key:
            return self._call_gemini_rest(
                api_key=gemini_key,
                prompt_text=prompt_text,
                cancel_event=cancel_event,
                on_text=on_text,
            )

        raise StudioExecutionError(
            "service_unavailable",
            "Layanan AI belum tersedia. Pastikan konfigurasi endpoint atau kunci layanan AI aktif.",
        )

    def _call_openai_compatible(
        self,
        base_url: str,
        api_key: str,
        prompt_text: str,
        cancel_event: threading.Event,
        on_text: Optional[Callable[[str], None]],
    ) -> str:
        endpoint = f"{base_url}/chat/completions" if not base_url.endswith("/chat/completions") else base_url
        model = os.environ.get("AI_MODEL", "gpt-4o-mini")
        payload = json.dumps(
            {
                "model": model,
                "messages": [{"role": "user", "content": prompt_text}],
                "stream": True,
            }
        ).encode("utf-8")

        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        req = urllib.request.Request(endpoint, data=payload, headers=headers, method="POST")
        accumulated = ""
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                for raw_line in resp:
                    if cancel_event.is_set():
                        raise StudioExecutionError("aborted", "Dihentikan oleh pengguna.")
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    if line.startswith("data:"):
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            chunk_obj = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue
                        choices = chunk_obj.get("choices") or []
                        if choices and isinstance(choices[0], dict):
                            delta = choices[0].get("delta") or {}
                            part = delta.get("content")
                            if isinstance(part, str) and part:
                                accumulated += part
                                if on_text is not None:
                                    on_text(accumulated)
                            elif not accumulated:
                                msg = (choices[0].get("message") or {}).get("content")
                                if isinstance(msg, str) and msg:
                                    accumulated = msg
                                    if on_text is not None:
                                        on_text(accumulated)
                    else:
                        # Respons JSON non-streaming
                        try:
                            full_obj = json.loads(line)
                            choices = full_obj.get("choices") or []
                            if choices and isinstance(choices[0], dict):
                                content = (choices[0].get("message") or {}).get("content")
                                if isinstance(content, str):
                                    accumulated += content
                        except json.JSONDecodeError:
                            continue
        except urllib.error.HTTPError as exc:
            self._raise_for_http_status(exc)
        except urllib.error.URLError as exc:
            raise StudioExecutionError(
                "service_unavailable",
                f"Layanan AI belum tersedia ({exc.reason}).",
            ) from exc

        if cancel_event.is_set():
            raise StudioExecutionError("aborted", "Dihentikan oleh pengguna.")
        if on_text is not None and accumulated:
            on_text(accumulated)
        return accumulated

    def _call_gemini_rest(
        self,
        api_key: str,
        prompt_text: str,
        cancel_event: threading.Event,
        on_text: Optional[Callable[[str], None]],
    ) -> str:
        model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
        endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}"
            f":generateContent?key={api_key}"
        )
        payload = json.dumps(
            {"contents": [{"role": "user", "parts": [{"text": prompt_text}]}]}
        ).encode("utf-8")
        req = urllib.request.Request(
            endpoint,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                if cancel_event.is_set():
                    raise StudioExecutionError("aborted", "Dihentikan oleh pengguna.")
                body = json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            self._raise_for_http_status(exc)
        except urllib.error.URLError as exc:
            raise StudioExecutionError(
                "service_unavailable",
                f"Layanan AI belum tersedia ({exc.reason}).",
            ) from exc

        candidates = body.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        if on_text is not None and text:
            on_text(text)
        return text

    @staticmethod
    def _raise_for_http_status(exc: urllib.error.HTTPError) -> None:
        if exc.code in (401, 403):
            raise StudioExecutionError("not_granted", "Izin belum diberikan untuk mengakses layanan AI.") from exc
        if exc.code == 429:
            raise StudioExecutionError(
                "rate_limited",
                "Terlalu banyak permintaan. Silakan coba beberapa saat lagi.",
            ) from exc
        raise StudioExecutionError("error", f"Kesalahan layanan AI (HTTP {exc.code}).") from exc


# ---------------------------------------------------------------------------
# Orkestrator Zero Agent & Multi Agent
# ---------------------------------------------------------------------------

class AgenticOrchestrator:
    def __init__(self, model_client: ModelServiceClient):
        self.model_client = model_client
        self._lock = threading.Lock()
        self._runs: Dict[str, RunSession] = {}

    def start_session(self, run_id: str) -> RunSession:
        session = RunSession(
            run_id=run_id,
            cancel_event=threading.Event(),
            started_mono=time.monotonic(),
        )
        with self._lock:
            self._runs[run_id] = session
        return session

    def cancel_session(self, run_id: str) -> bool:
        with self._lock:
            session = self._runs.get(run_id)
        if session is None:
            return False
        session.cancel_event.set()
        return True

    def finish_session(self, run_id: str) -> None:
        with self._lock:
            self._runs.pop(run_id, None)

    def execute(
        self,
        run_id: str,
        mode: str,
        goal: str,
        agents: List[AgentProfile],
        emit: Callable[[Dict[str, Any]], None],
    ) -> None:
        session = self.start_session(run_id)
        cancel_event = session.cancel_event

        try:
            if mode == "zero":
                self._run_zero(goal, session, emit)
            else:
                self._run_multi(goal, agents, session, emit)

            if cancel_event.is_set():
                raise StudioExecutionError("aborted", "Dihentikan oleh pengguna.")

            total_ms = int((time.monotonic() - session.started_mono) * 1000)
            emit({"event": "done", "total_ms": total_ms})
        except BaseException as exc:
            total_ms = int((time.monotonic() - session.started_mono) * 1000)
            code, msg = translate_error_to_indonesian(exc)
            if code == "aborted" or cancel_event.is_set():
                emit({"event": "aborted", "message": "Dihentikan oleh pengguna", "total_ms": total_ms})
            else:
                emit({"event": "error", "code": code, "message": msg, "total_ms": total_ms})
        finally:
            self.finish_session(run_id)

    def _run_zero(
        self,
        goal: str,
        session: RunSession,
        emit: Callable[[Dict[str, Any]], None],
    ) -> None:
        emit({"event": "log", "agent": "sistem", "message": f"Tujuan (Zero agent): {goal}", "is_error": False})

        def _on_stream(text: str) -> None:
            emit({"event": "result_chunk", "text": text})

        output = self.model_client.call_model(goal, session.cancel_event, on_text=_on_stream)
        emit({"event": "result_final", "text": output})
        emit({"event": "log", "agent": "model", "message": "Jawaban langsung selesai diterima.", "is_error": False})

    def _run_multi(
        self,
        goal: str,
        agents: List[AgentProfile],
        session: RunSession,
        emit: Callable[[Dict[str, Any]], None],
    ) -> None:
        emit({"event": "log", "agent": "sistem", "message": f"Tujuan (Multi agent): {goal}", "is_error": False})

        active_agents = [a for a in agents if a.active]
        if not active_agents:
            raise StudioExecutionError(
                "no_active_agents",
                "Tidak ada agen aktif. Aktifkan minimal satu agen untuk mode Multi agent.",
            )

        planner = next(
            (a for a in active_agents if a.name.strip().lower() == "perencana"),
            active_agents[0],
        )

        emit({
            "event": "log",
            "agent": planner.name.lower(),
            "message": "Meminta rencana langkah (maksimal 5 langkah)...",
            "is_error": False,
        })
        emit({"event": "agent_status", "agent_id": planner.agent_id, "status": "bekerja"})
        plan_start = time.monotonic()

        try:
            active_summary = "\n".join(f"- {a.name}: {a.role}" for a in active_agents)
            planner_prompt = "\n".join([
                f"Peran Anda: {planner.role}",
                "Daftar agen aktif yang tersedia:",
                active_summary,
                "",
                f"Tujuan: {goal}",
                "",
                "Pecah tujuan menjadi maksimal 5 langkah berurutan menggunakan agen aktif di atas.",
                'Balas HANYA dengan JSON valid tanpa teks tambahan: {"steps":[{"agent":"nama agen","task":"tugas singkat"}]}',
            ])
            raw_plan = self.model_client.call_model(planner_prompt, session.cancel_event, on_text=None)
            plan_ms = int((time.monotonic() - plan_start) * 1000)
            emit({
                "event": "agent_status",
                "agent_id": planner.agent_id,
                "status": "selesai",
                "elapsed_ms": plan_ms,
            })
        except BaseException as exc:
            plan_ms = int((time.monotonic() - plan_start) * 1000)
            code, _ = translate_error_to_indonesian(exc)
            emit({
                "event": "agent_status",
                "agent_id": planner.agent_id,
                "status": "siap" if code == "aborted" else "gagal",
                "elapsed_ms": plan_ms,
            })
            raise

        steps = parse_plan_steps(raw_plan, active_agents)
        if not steps:
            fallback_agent = active_agents[0]
            emit({
                "event": "log",
                "agent": "sistem",
                "message": (
                    f"Rencana JSON tidak valid atau kosong. Seluruh tugas dikirim ke "
                    f"{fallback_agent.name} dengan tugas = tujuan."
                ),
                "is_error": False,
            })
            steps = [PlannedStep(agent=fallback_agent, task=goal)]
        else:
            ringkasan = " | ".join(f"{idx}. [{s.agent.name}] {s.task}" for idx, s in enumerate(steps, start=1))
            emit({
                "event": "log",
                "agent": planner.name.lower(),
                "message": f"Rencana ({len(steps)} langkah): {ringkasan}",
                "is_error": False,
            })

        previous_result = ""
        total_steps = len(steps)

        for idx, step in enumerate(steps, start=1):
            if session.cancel_event.is_set():
                raise StudioExecutionError("aborted", "Dihentikan oleh pengguna.")

            agent = step.agent
            emit({
                "event": "log",
                "agent": agent.name.lower(),
                "message": f"Mulai langkah {idx}/{total_steps}: {step.task}",
                "is_error": False,
            })
            emit({"event": "agent_status", "agent_id": agent.agent_id, "status": "bekerja"})
            step_start = time.monotonic()

            try:
                step_prompt = "\n".join([
                    f"Peran agen: {agent.role}",
                    f"Tujuan keseluruhan: {goal}",
                    f"Tugas saat ini (Langkah {idx} dari {total_steps}): {step.task}",
                    "",
                    "Hasil langkah sebelumnya:",
                    previous_result if previous_result else "(Belum ada langkah sebelumnya)",
                ])

                def _on_step_stream(text: str) -> None:
                    emit({"event": "result_chunk", "text": text})

                step_output = self.model_client.call_model(
                    step_prompt,
                    session.cancel_event,
                    on_text=_on_step_stream,
                )
                duration_ms = int((time.monotonic() - step_start) * 1000)
                emit({
                    "event": "agent_status",
                    "agent_id": agent.agent_id,
                    "status": "selesai",
                    "elapsed_ms": duration_ms,
                })
            except BaseException as exc:
                duration_ms = int((time.monotonic() - step_start) * 1000)
                code, _ = translate_error_to_indonesian(exc)
                emit({
                    "event": "agent_status",
                    "agent_id": agent.agent_id,
                    "status": "siap" if code == "aborted" else "gagal",
                    "elapsed_ms": duration_ms,
                })
                raise

            previous_result = step_output
            emit({
                "event": "step_chip",
                "step": idx,
                "agent": agent.name,
                "output": step_output,
                "duration_ms": duration_ms,
            })
            emit({"event": "result_final", "text": step_output})
            emit({
                "event": "log",
                "agent": agent.name.lower(),
                "message": f"Selesai langkah {idx}/{total_steps} ({duration_ms / 1000.0:.1f} dtk).",
                "is_error": False,
            })


# ---------------------------------------------------------------------------
# Server HTTP + NDJSON Streaming untuk Komunikasi dengan Java UI
# ---------------------------------------------------------------------------

class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_handler(orchestrator: AgenticOrchestrator, session_token: str):
    class StudioRequestHandler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            # Kurangi noise stdout; error dicatat lewat JSON event
            return

        def _authorized(self) -> bool:
            if not session_token:
                return True
            return self.headers.get("X-Studio-Token", "") == session_token

        def _send_json(self, code: int, payload: Dict[str, Any]) -> None:
            raw = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json_body(self) -> Optional[Dict[str, Any]]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return None
            if length <= 0 or length > 2_000_000:
                return None
            raw = self.rfile.read(length)
            try:
                obj = json.loads(raw.decode("utf-8"))
                return obj if isinstance(obj, dict) else None
            except (UnicodeDecodeError, json.JSONDecodeError):
                return None

        def do_GET(self) -> None:
            if not self._authorized():
                self._send_json(401, {"ok": False, "message": "Token sesi tidak valid."})
                return
            if self.path == "/api/health":
                ok, code, msg = orchestrator.model_client.check_availability()
                self._send_json(200, {"available": ok, "code": code, "message": msg})
                return
            self._send_json(404, {"ok": False, "message": "Endpoint tidak ditemukan."})

        def do_POST(self) -> None:
            if not self._authorized():
                self._send_json(401, {"ok": False, "message": "Token sesi tidak valid."})
                return

            body = self._read_json_body()
            if body is None:
                self._send_json(400, {"ok": False, "message": "Body JSON tidak valid."})
                return

            if self.path == "/api/cancel":
                run_id = str(body.get("run_id") or "")
                cancelled = orchestrator.cancel_session(run_id)
                self._send_json(200, {"ok": cancelled, "run_id": run_id})
                return

            if self.path == "/api/run":
                run_id = str(body.get("run_id") or secrets.token_hex(8))
                mode = "zero" if body.get("mode") == "zero" else "multi"
                goal = str(body.get("goal") or "").strip()
                raw_agents = body.get("agents") or []

                agents: List[AgentProfile] = []
                if isinstance(raw_agents, list):
                    for item in raw_agents:
                        if not isinstance(item, dict):
                            continue
                        agents.append(
                            AgentProfile(
                                agent_id=str(item.get("id") or ""),
                                name=str(item.get("name") or ""),
                                role=str(item.get("role") or ""),
                                active=bool(item.get("active", True)),
                            )
                        )

                if not goal:
                    self._send_json(400, {"ok": False, "message": "Tujuan tidak boleh kosong."})
                    return

                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()

                emit_lock = threading.Lock()

                def _emit(event_obj: Dict[str, Any]) -> None:
                    line = (json.dumps(event_obj, ensure_ascii=False) + "\n").encode("utf-8")
                    with emit_lock:
                        try:
                            self.wfile.write(line)
                            self.wfile.flush()
                        except OSError:
                            orchestrator.cancel_session(run_id)

                orchestrator.execute(
                    run_id=run_id,
                    mode=mode,
                    goal=goal,
                    agents=agents,
                    emit=_emit,
                )
                return

            self._send_json(404, {"ok": False, "message": "Endpoint tidak ditemukan."})

    return StudioRequestHandler


def main() -> int:
    host = "127.0.0.1"
    port = int(os.environ.get("STUDIO_PORT", "0"))
    token = os.environ.get("STUDIO_TOKEN", "")
    orchestrator = AgenticOrchestrator(ModelServiceClient())
    server = ThreadingHTTPServer((host, port), make_handler(orchestrator, token))
    actual_port = server.server_address[1]
    # Kirim baris kesiapan ke Java ProcessBuilder
    print(json.dumps({"ready": True, "port": actual_port}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
