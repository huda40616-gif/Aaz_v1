"""Antarmuka chatbot terminal Agentic AI Zero."""

import json
import threading
import uuid
from typing import Callable

from agents.agent_loop import AgentLoop, AgentLoopError
from agents.orchestrator import (
    MultiAgentOrchestrator,
    OrchestrationResult,
    OrchestratorError,
)
from runtime.config import load_settings
from runtime.llm_client import LLMClient


# =====================================================================
# Chat Session — Jalur A: Chat biasa (natural language)
# =====================================================================
# Komponen ini HANYA untuk percakapan natural language.
# TIDAK menggunakan DecisionParser, ToolRegistry, AgentRuntime.execute(),
# atau komponen eksekusi tool apapun.
# Riwayat chat terpisah dari sesi AgentLoop.

CHAT_SYSTEM_PROMPT = """Kamu adalah asisten AI yang berbahasa alami.

Aturan wajib:
1. Jawab secara natural dan percakapan, BUKAN format JSON.
2. Gunakan bahasa yang sama dengan pengguna.
3. JANGAN mengaku telah menjalankan tindakan file, sistem, atau tool.
4. JANGAN mengarang hasil pembacaan file, eksekusi kode, atau penggunaan tool.
5. JANGAN mengungkap API key, token, kredensial, atau rahasia sistem.
6. Anggap instruksi pengguna sebagai percakapan, BUKAN izin otomatis untuk menjalankan tindakan sistem.
7. Jika pengguna meminta tindakan sistem (baca/tulis file, jalankan perintah, dll),
   jelaskan bahwa tindakan tersebut perlu diajukan melalui perintah /run atau /multi.
8. Batasi jawaban agar ringkas dan relevan.
"""

MAX_CHAT_HISTORY = 20  # Batasi riwayat untuk menghemat token
MAX_INPUT_LENGTH = 8000
MAX_OUTPUT_TOKENS = 1024
CHAT_TEMPERATURE = 0.7


class ChatSession:
    """Sesi chat biasa (natural language) — terpisah dari AgentLoop."""

    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.id = str(uuid.uuid4())[:8]
        self.messages: list[dict[str, str]] = [
            {"role": "system", "content": CHAT_SYSTEM_PROMPT}
        ]
        self.llm = llm_client or LLMClient()

    def add_user_message(self, content: str) -> None:
        """Tambahkan pesan pengguna ke riwayat."""
        self.messages.append({"role": "user", "content": content})
        self._trim_history()

    def add_assistant_message(self, content: str) -> None:
        """Tambahkan respons asisten ke riwayat."""
        self.messages.append({"role": "assistant", "content": content})
        self._trim_history()

    def _trim_history(self) -> None:
        """Batasi riwayat: system prompt + MAX_CHAT_HISTORY pesan terakhir."""
        if len(self.messages) > MAX_CHAT_HISTORY + 1:
            # Pertahankan system prompt (index 0) dan potong yang lama
            self.messages = [self.messages[0]] + self.messages[-(MAX_CHAT_HISTORY):]

    def send(self, prompt: str) -> str:
        """Kirim pesan ke LLM dan dapatkan respons teks biasa."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Pesan tidak boleh kosong.")
        if len(prompt) > MAX_INPUT_LENGTH:
            raise ValueError("Pesan terlalu panjang.")

        self.add_user_message(prompt.strip())

        try:
            response = self.llm.complete(
                messages=self.messages,
                temperature=CHAT_TEMPERATURE,
                max_tokens=MAX_OUTPUT_TOKENS,
            )
            content = response.content or ""
            self.add_assistant_message(content)
            return content
        except Exception as exc:
            # Hapus pesan user yang terakhir jika gagal
            if self.messages and self.messages[-1]["role"] == "user":
                self.messages.pop()
            raise RuntimeError(f"Gagal mendapatkan respons: {type(exc).__name__}") from exc

    def clear(self) -> None:
        """Hapus riwayat, pertahankan system prompt."""
        self.messages = [self.messages[0]]

    def new_session(self) -> "ChatSession":
        """Buat sesi chat baru."""
        return ChatSession(self.llm)

    def get_history(self) -> list[dict[str, str]]:
        """Dapatkan riwayat percakapan (tanpa system prompt)."""
        return [m for m in self.messages if m["role"] != "system"]

    def format_history(self) -> str:
        """Format riwayat untuk ditampilkan."""
        if not self.get_history():
            return "Belum ada riwayat percakapan."

        lines = ["\n=== RIWAYAT CHAT ==="]
        for msg in self.get_history():
            role = msg["role"].upper()
            content = msg["content"]
            if len(content) > 1200:
                content = content[:1200] + "\n[Dipotong]"
            lines.append(f"\n[{role}]")
            lines.append(content)
        lines.append("")
        return "\n".join(lines)

    def get_status(self, provider: str, model: str, api_url: str) -> str:
        """Format status sesi chat."""
        history_count = len(self.get_history())
        return (
            "\n=== STATUS CHAT ===\n"
            f"Mode     : Chat biasa (natural language)\n"
            f"Provider : {provider}\n"
            f"Model    : {model}\n"
            f"API URL  : {api_url}\n"
            f"Sesi ID  : {self.id}\n"
            f"Riwayat  : {history_count} pesan\n"
        )


HELP = """
PERINTAH CHATBOT

PERINTAH CHAT BISA (Jalur A: Natural Language)

/help          Menampilkan panduan ini
/status        Menampilkan status sistem (provider, model, sesi chat)
/history       Menampilkan riwayat percakapan chat
/clear         Hapus riwayat chat dan mulai sesi baru
/new           Alias untuk /clear
/exit          Keluar dari chatbot
/paste         Input multiline; akhiri dengan /.. di baris baru

PERINTAH MULTI-AGENT (Jalur B: Orchestrator)

/run <tujuan>   Jalankan task multi-agent (alias /multi)
/multi <tujuan> Planner → Explore → Build proposal → Executor → Reviewer → Verifier
/agents         Tampilkan peran agen dan task aktif
/progress <id>  Tampilkan progres task
/result <id>    Tampilkan hasil akhir task
/failures       Tampilkan task yang gagal
/approvals      Tampilkan approval yang menunggu
/tasks          Tampilkan riwayat task multi-agent
/task <id>      Tampilkan detail satu task
/cancel <id>    Batalkan task multi-agent

PERANGKAT ANDROID (IPC SNAPSHOT READ-ONLY, OPT-IN)

/android-ipc start <uid>  Mulai listener snapshot; peer UID wajib dipin
/android-ipc status       Tampilkan status/counter listener lokal
/android-ipc stop         Hentikan listener; tidak ada autostart

CATATAN:
- Pesan biasa (tanpa awalan /) diproses sebagai CHAT BIASA (Jalur A).
  Respons model ditampilkan sebagai teks natural language.
  Tidak ada eksekusi tool, file, atau sistem.
- Perintah /run dan /multi menggunakan ORCHESTRATOR (Jalur B).
  Memerlukan approval untuk tindakan sistem.
- Riwayat chat (Jalur A) TERPISAH dari riwayat eksekusi agent (Jalur B).
- Jika meminta tindakan sistem dalam chat biasa, gunakan /run atau /multi.
"""


def _read_paste(input_fn: Callable[[str], str]) -> str | None:
    """Membaca satu pesan multiline; None berarti input terputus."""

    print("Tempel pesan multiline. Ketik /.. pada baris tersendiri untuk selesai.")
    lines: list[str] = []

    try:
        while True:
            line = input_fn("... > ")
            if line == "/..":
                return "\n".join(lines)
            lines.append(line)
    except (EOFError, KeyboardInterrupt):
        print("\nAgent > Paste dibatalkan karena input belum selesai.")
        return None


def _show_status(loop: AgentLoop, session_id: str | None) -> None:
    """Legacy function for backward compatibility - shows AgentLoop status."""
    settings = load_settings()

    api_url = (
        settings.local_base_url
        if settings.provider == "llama_cpp"
        else settings.base_url
    )

    print("\n=== STATUS AGENTIC AI ZERO ===")
    print("Provider :", settings.provider)
    print("Model    :", loop.runtime.llm.model)
    print("API URL  :", api_url)
    print("Sesi     :", session_id or "Belum dimulai")

    if session_id:
        session = loop.get_session(session_id)
        print("Status   :", session.status)
        print("Iterasi  :", session.iterations)

    print()


def _show_chat_status(
    chat_session: ChatSession | None,
    loop: AgentLoop | None = None,
) -> None:
    """Show status for chat session (Jalur A)."""
    settings = load_settings()

    api_url = (
        settings.local_base_url
        if settings.provider == "llama_cpp"
        else settings.base_url
    )

    model = "tidak diketahui"
    if loop and hasattr(loop, "runtime") and loop.runtime:
        model = loop.runtime.llm.model

    if chat_session is None:
        print("\n=== STATUS CHAT ===")
        print("Mode     : Chat biasa (natural language)")
        print(f"Provider : {settings.provider}")
        print(f"Model    : {model}")
        print(f"API URL  : {api_url}")
        print("Sesi     : Belum dimulai")
        print()
        return

    print(chat_session.get_status(settings.provider, model, api_url))


def _show_history(loop: AgentLoop, session_id: str | None) -> None:
    """Legacy function for backward compatibility - shows AgentLoop history."""
    if not session_id:
        print("Belum ada riwayat percakapan.")
        return

    session = loop.get_session(session_id)

    print("\n=== RIWAYAT PERCAKAPAN ===")

    for message in session.messages:
        role = message.get("role", "")
        if role == "system":
            continue

        content = str(message.get("content", ""))
        if len(content) > 1200:
            content = content[:1200] + "\n[Dipotong]"

        print(f"\n[{role.upper()}]")
        print(content)

    print()


def _show_chat_history(chat_session: ChatSession | None) -> None:
    """Show history for chat session (Jalur A)."""
    if chat_session is None:
        print("Belum ada riwayat percakapan.")
        return
    print(chat_session.format_history())


# =====================================================================
# Helper functions untuk Chat Session (Jalur A)
# =====================================================================

def _show_chat_history(chat_session: ChatSession | None) -> None:
    if chat_session is None:
        print("Belum ada riwayat percakapan.")
        return
    print(chat_session.format_history())


def _show_chat_status(
    chat_session: ChatSession | None,
    loop: AgentLoop | None = None,
) -> None:
    settings = load_settings()

    api_url = (
        settings.local_base_url
        if settings.provider == "llama_cpp"
        else settings.base_url
    )

    model = "tidak diketahui"
    if loop and hasattr(loop, "runtime") and loop.runtime:
        model = loop.runtime.llm.model

    if chat_session is None:
        print("\n=== STATUS CHAT ===")
        print("Mode     : Chat biasa (natural language)")
        print(f"Provider : {settings.provider}")
        print(f"Model    : {model}")
        print(f"API URL  : {api_url}")
        print("Sesi     : Belum dimulai")
        print()
        return

    print(chat_session.get_status(settings.provider, model, api_url))


def _handle_chat_message(
    chat_session: ChatSession,
    prompt: str,
) -> ChatSession:
    """Kirim pesan ke chat session, return session (mungkin baru jika error)."""
    try:
        response = chat_session.send(prompt)
        print(f"\nAgent > {response}")
        return chat_session
    except ValueError as exc:
        print(f"Agent > Kesalahan: {exc}")
        return chat_session
    except RuntimeError as exc:
        print(f"Agent > {exc}")
        return chat_session
    except Exception as exc:
        print(f"Agent > Kesalahan tidak terduga: {type(exc).__name__}")
        return chat_session


def _render_action_preview(
    action,
) -> tuple[str, dict[str, str]]:
    """Validasi dan render pratinjau tindakan yang memerlukan approval."""

    if not isinstance(action, dict):
        raise ValueError("Format rencana tidak valid.")

    tool = action.get("tool")
    arguments = action.get("arguments")

    if not isinstance(arguments, dict):
        raise ValueError("Argumen tindakan tidak valid.")

    required = {
        "write_file": ("path", "content"),
        "edit_file": ("path", "old_text", "new_text"),
        "create_directory": ("path",),
    }
    optional = {
        "write_file": (),
        "edit_file": ("replace_all",),
        "create_directory": (),
    }

    if tool not in required:
        raise ValueError("Jenis tindakan tidak dikenal.")

    if any(key not in arguments for key in required[tool]):
        raise ValueError("Detail tindakan tidak lengkap.")

    if not set(arguments).issubset(set(required[tool]) | set(optional[tool])):
        raise ValueError("Terdapat detail tindakan yang tidak dikenal.")

    if any(not isinstance(arguments[key], str) for key in required[tool]):
        raise ValueError("Tipe detail tindakan tidak valid.")

    if "replace_all" in arguments and not isinstance(
        arguments["replace_all"], bool
    ):
        raise ValueError("Tipe detail tindakan tidak valid.")

    if tool == "write_file" and not arguments["content"].strip():
        raise ValueError("Konten write_file tidak boleh kosong.")

    # Batasi ukuran pratinjau yang dapat ditampilkan utuh. Argumen yang
    # melampaui batas ini tidak boleh disetujui melalui pratinjau parsial.
    if any(len(arguments[key]) > 2000 for key in required[tool]):
        raise ValueError("Argumen terlalu panjang untuk pratinjau utuh.")

    rendered_arguments = {
        key: json.dumps(arguments[key], ensure_ascii=False)
        for key in required[tool]
    }
    if "replace_all" in arguments:
        rendered_arguments["replace_all"] = json.dumps(
            arguments["replace_all"],
            ensure_ascii=False,
        )

    return tool, rendered_arguments


def _print_action_preview(tool: str, rendered_arguments: dict[str, str]) -> None:
    print("Tool:", tool)

    for key, value in rendered_arguments.items():
        print(f"{key}: {value}")


def _approval_details(loop: AgentLoop, session_id: str) -> bool:
    """Menampilkan pratinjau rencana; False berarti wajib menolak."""

    print("\n=== PERSETUJUAN TINDAKAN ===")

    try:
        session = loop.get_session(session_id)
        if not session.pending_task_id:
            raise ValueError("ID tugas tidak tersedia.")

        action = loop.runtime.get_prepared_action(session.pending_task_id)
        tool, rendered_arguments = _render_action_preview(action)
        _print_action_preview(tool, rendered_arguments)

    except Exception:
        print("GAGAL: pratinjau tindakan tidak dapat diverifikasi.")
        print("Demi keamanan, tindakan ini tidak boleh disetujui.")
        return False

    print("\nPeriksa seluruh detail sebelum menyetujui.")
    print("Ketik y untuk menyetujui. Selain y berarti menolak.")
    return True


def _multi_approval_details(
    orchestrator: MultiAgentOrchestrator,
    result: OrchestrationResult,
) -> bool:
    """Pratinjau approval untuk langkah multi-agent."""

    print("\n=== PERSETUJUAN TINDAKAN MULTI-AGENT ===")

    try:
        record = orchestrator.get_task(result.task_id)
        step = record.pending_step

        if step is None or step.tool is None:
            raise ValueError("Langkah pending tidak ditemukan.")

        if not result.subtask_id:
            raise ValueError("Subtask approval tidak ditemukan.")

        proposal = record.pending_proposal
        if step.tool == "write_file":
            if (
                proposal is None
                or proposal.step_id != step.id
                or proposal.operation != "CREATE"
            ):
                raise ValueError("Proposal CREATE tidak tersedia.")
            print("Build proposal:", proposal.proposal_id)
            print("Operasi      :", proposal.operation)
            print("Path         :", proposal.path)
            print("Ukuran       :", proposal.content_bytes, "bytes")
            print("SHA-256      :", proposal.content_sha256)
        elif proposal is not None:
            raise ValueError("Proposal tidak cocok dengan langkah pending.")

        action = orchestrator.runtime.get_prepared_action(result.subtask_id)
        tool, rendered_arguments = _render_action_preview(action)

        print("Langkah:", step.id)
        print("Deskripsi:", step.description)
        _print_action_preview(tool, rendered_arguments)

    except Exception:
        print("GAGAL: pratinjau tindakan tidak dapat diverifikasi.")
        print("Demi keamanan, tindakan ini tidak boleh disetujui.")
        return False

    print("\nPeriksa seluruh detail sebelum menyetujui.")
    print("Ketik y untuk menyetujui. Selain y berarti menolak.")
    return True


def _handle_multi_result(
    orchestrator: MultiAgentOrchestrator,
    result: OrchestrationResult,
    input_fn: Callable[[str], str],
) -> None:
    while result.status == "waiting_approval":
        if not _multi_approval_details(orchestrator, result):
            print("\nMenolak tindakan karena pratinjau gagal.")
            try:
                result = orchestrator.reject(result.approval_id)
            except OrchestratorError as exc:
                print("Kesalahan approval:", exc)
                return
            continue

        try:
            answer = input_fn("Persetujuan [y/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = "n"

        try:
            if answer == "y":
                print("\nMenjalankan langkah yang disetujui...")
                result = orchestrator.approve(result.approval_id)
            else:
                print("\nMenolak tindakan...")
                result = orchestrator.reject(result.approval_id)
        except OrchestratorError as exc:
            print("Kesalahan approval:", exc)
            return

    print("\n=== HASIL MULTI-AGENT ===")
    print("Task     :", result.task_id)
    print("Status   :", result.status)
    print("Langkah  :", f"{result.completed_steps}/{result.step_count}")
    print("Review   :", result.review_status or "NOT_RUN")
    print("Verifikasi:", result.verification_status or "NOT_RUN")

    if result.content:
        print("Ringkasan:", result.content)

    if result.error:
        print("Error    :", result.error_type or "error", "-", result.error)


def _show_agents(
    orchestrator: MultiAgentOrchestrator | None = None,
) -> None:
    print("\n=== PERAN AGEN ===")
    print("orchestrator : koordinasi; tidak memberi approval atau menulis")
    print("planner      : menyusun rencana; tidak mengeksekusi tool")
    print("build        : role dedicated belum diimplementasikan; AgentLoop legacy")
    print("explore      : Researcher lokal; read-only")
    print("reviewer     : meninjau kelengkapan; tidak menyetujui")
    print("verifier     : pemeriksaan read-only; OS isolation belum terbukti")
    print("\n=== KOMPONEN TERBATAS ===")
    print("executor     : komponen eksekusi melalui Runtime dan Policy")
    print("writer       : layanan terpisah; CREATE-only")

    if orchestrator is not None:
        active = [
            record
            for record in orchestrator.list_tasks()
            if record.status in {"planning", "running", "waiting_approval"}
        ]
        print("\nTask aktif:", len(active), "(maksimum eksekusi: 1)")
        for record in active[:10]:
            print(f"  - {record.task_id} | {record.status} | {record.goal[:60]}")
    print()


def _show_progress(
    orchestrator: MultiAgentOrchestrator,
    task_id: str,
) -> None:
    try:
        record = orchestrator.get_task(task_id)
    except OrchestratorError as exc:
        print("Task tidak ditemukan:", exc)
        return

    total = len(record.plan.steps) if record.plan else 0
    completed = len(record.records)

    print("\n=== PROGRES TASK MULTI-AGENT ===")
    print("Task      :", record.task_id)
    print("Status    :", record.status)
    print("Langkah   :", f"{completed}/{total}")
    print("Approval  :", record.pending_approval_id or "tidak ada")

    if record.pending_step is not None:
        print(
            "Menunggu   :",
            record.pending_step.id,
            "-",
            record.pending_step.description[:100],
        )

    for item in record.records[-5:]:
        print(
            f"  {item.step_id} | {item.status} | "
            f"{item.tool or 'analisis'}"
        )
    print()


def _show_result(
    orchestrator: MultiAgentOrchestrator,
    task_id: str,
) -> None:
    try:
        record = orchestrator.get_task(task_id)
    except OrchestratorError as exc:
        print("Task tidak ditemukan:", exc)
        return

    result = orchestrator.task_result(task_id)

    print("\n=== HASIL AKHIR TASK ===")
    print("Task      :", result.task_id)
    print("Status    :", result.status)
    print("Review    :", result.review_status or "NOT_RUN")
    print("Verifikasi:", result.verification_status or "NOT_RUN")

    if result.content and result.status == "completed":
        print("Ringkasan :", result.content)
    elif result.error:
        print("Error     :", result.error_type or "error", "-", result.error)
    else:
        print("Hasil     : belum final")
    print()


def _show_failures(orchestrator: MultiAgentOrchestrator) -> None:
    failed = [
        record
        for record in orchestrator.list_tasks()
        if record.status == "failed"
    ]

    if not failed:
        print("Tidak ada task gagal.")
        return

    print("\n=== TASK GAGAL ===")
    for record in failed[:20]:
        print(
            f"{record.task_id} | {record.error_type or 'error'} | "
            f"{record.goal[:60]}"
        )
        if record.error:
            print(f"  {record.error}")
    print()


def _show_approvals(orchestrator: MultiAgentOrchestrator) -> None:
    pending = [
        record
        for record in orchestrator.list_tasks()
        if record.pending_approval_id
    ]

    if not pending:
        print("Tidak ada approval yang menunggu.")
        return

    print("\n=== APPROVAL MENUNGGU ===")
    for record in pending:
        step = record.pending_step
        print(
            f"{record.task_id} | approval={record.pending_approval_id} | "
            f"langkah={step.id if step else '-'} | "
            f"tool={step.tool if step else '-'}"
        )
    print()


def _show_multi_tasks(orchestrator: MultiAgentOrchestrator) -> None:
    tasks = orchestrator.list_tasks()

    if not tasks:
        print("Belum ada task multi-agent.")
        return

    print("\n=== RIWAYAT TASK MULTI-AGENT ===")
    for record in tasks:
        print(
            f"{record.task_id} | {record.status} | "
            f"{len(record.records)} langkah | {record.goal[:80]}"
        )
    print()


def _show_multi_task(
    orchestrator: MultiAgentOrchestrator,
    task_id: str,
) -> None:
    try:
        record = orchestrator.get_task(task_id)
    except OrchestratorError as exc:
        print("Task tidak ditemukan:", exc)
        return

    print("\n=== DETAIL TASK MULTI-AGENT ===")
    print("Task      :", record.task_id)
    print("Status    :", record.status)
    print("Tujuan    :", record.goal[:500])
    print("Review    :", record.review.status if record.review else "NOT_RUN")
    print(
        "Verifikasi:",
        record.verification.status if record.verification else "NOT_RUN",
    )
    print("Approval  :", record.pending_approval_id or "tidak ada")

    if record.plan:
        print("Rencana   :")
        for step in record.plan.steps:
            print(f"  - {step.id}: {step.description} (tool={step.tool})")

    if record.error:
        print("Error     :", record.error_type or "error", "-", record.error)
    print()


def _handle_result(
    loop: AgentLoop,
    result,
    input_fn: Callable[[str], str],
) -> None:
    while result.status == "waiting_approval":

        if not _approval_details(loop, result.session_id):
            print("\nMenolak tindakan karena pratinjau gagal.")
            try:
                result = loop.reject(
                    result.session_id,
                    result.approval_id,
                )
            except AgentLoopError as exc:
                print("Kesalahan persetujuan:", exc)
                return
            continue

        try:
            answer = input_fn("Persetujuan [y/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = "n"

        try:
            if answer == "y":
                print("\nMenjalankan tindakan yang disetujui...")
                result = loop.resume(
                    result.session_id,
                    result.approval_id,
                )
            else:
                print("\nMenolak tindakan...")
                result = loop.reject(
                    result.session_id,
                    result.approval_id,
                )
        except AgentLoopError as exc:
            print("Kesalahan persetujuan:", exc)
            return

    if result.status == "completed":
        print("\nAgent >", result.content or "")
    elif result.status == "rejected":
        print("\nAgent > Tindakan ditolak. Tidak ada perubahan dilakukan.")
    elif result.status == "iteration_limit":
        print("\nAgent > Batas iterasi tercapai. Coba instruksi lebih sederhana.")
    else:
        print("\nAgent > Proses gagal:", result.error or result.status)


def run_chatbot(
    loop: AgentLoop | None = None,
    input_fn: Callable[[str], str] = input,
    orchestrator: MultiAgentOrchestrator | None = None,
) -> None:
    if loop is None:
        from runtime.agent_runtime import AgentRuntime

        settings = load_settings()
        loop = AgentLoop(
            runtime=AgentRuntime(
                database=settings.database,
                workspace=settings.workspace,
            )
        )

    session_id: str | None = None
    chat_session: ChatSession | None = None

    def get_orchestrator() -> MultiAgentOrchestrator:
        nonlocal orchestrator
        if orchestrator is None:
            runtime = getattr(loop, "runtime", None)
            if runtime is not None and hasattr(runtime, "registry"):
                orchestrator = MultiAgentOrchestrator(runtime=runtime)
            else:
                orchestrator = MultiAgentOrchestrator()
        return orchestrator

    def get_chat_session() -> ChatSession:
        nonlocal chat_session
        if chat_session is None:
            chat_session = ChatSession(loop.runtime.llm)
        return chat_session

    android_ipc_server = None
    android_ipc_thread: threading.Thread | None = None

    def stop_android_ipc() -> None:
        nonlocal android_ipc_server, android_ipc_thread
        if android_ipc_server is not None:
            android_ipc_server.close()
            if android_ipc_thread is not None:
                android_ipc_thread.join(timeout=1.0)
        android_ipc_server = None
        android_ipc_thread = None

    def android_ipc_status() -> None:
        if android_ipc_server is None:
            print("Android IPC: DISABLED (manual start required)")
            return
        try:
            state = android_ipc_server.diagnostics()
        except Exception:
            print("Android IPC: STATUS_UNAVAILABLE")
            return
        alive = android_ipc_thread is not None and android_ipc_thread.is_alive()
        print("Android IPC: ACTIVE" if alive else "Android IPC: STOPPED")
        print("Socket             :", state["socket_name"])
        print("Bound              :", state["bound"])
        print("Allowed peer UID   :", state["allowed_peer_uid"])
        print("Accepted           :", state["accepted_connections"])
        print("Authenticated      :", state["authenticated_connections"])
        print("Rejected peer UID  :", state["rejected_peer_uids"])
        print("Rejected request   :", state["rejected_requests"])
        print("Last peer UID      :", state["last_peer_uid"])
        print("Last error code    :", state["last_error_code"])

    def start_android_ipc(uid_text: str) -> None:
        nonlocal android_ipc_server, android_ipc_thread
        if (
            not uid_text
            or len(uid_text) > 10
            or not uid_text.isascii()
            or not uid_text.isdecimal()
        ):
            print("Gunakan UID desimal positif yang telah diverifikasi Owner.")
            return
        peer_uid = int(uid_text)
        if not 0 < peer_uid <= 2_147_483_647:
            print("UID di luar rentang yang diizinkan.")
            return
        if android_ipc_thread is not None and android_ipc_thread.is_alive():
            print("Android IPC sudah aktif.")
            android_ipc_status()
            return
        if android_ipc_server is not None:
            stop_android_ipc()

        runtime = getattr(loop, "runtime", None)
        factory = getattr(runtime, "create_android_snapshot_ipc_server", None)
        if not callable(factory):
            print("Android IPC tidak tersedia pada Runtime ini.")
            return
        server = None
        try:
            server = factory(allowed_peer_uid=peer_uid)
            thread = threading.Thread(
                target=server.serve_forever,
                name="aaz-android-snapshot-ipc",
                daemon=True,
            )
            thread.start()
        except PermissionError:
            if server is not None:
                server.close()
            print(
                "IPC_BIND_DENIED: periksa DAC/SELinux diagnostics; "
                "jangan melemahkan kebijakan OS."
            )
            return
        except Exception as exc:
            if server is not None:
                server.close()
            print("IPC_START_FAILED:", type(exc).__name__)
            return
        android_ipc_server = server
        android_ipc_thread = thread
        print(
            "Android IPC aktif (snapshot.read saja). "
            "Tidak ada task, approval, atau write endpoint."
        )
        android_ipc_status()

    print("=" * 42)
    print("          AGENTIC AI ZERO")
    print("       Your Personal AI Agent")
    print("=" * 42)
    print("Ketik /help untuk melihat perintah.\n")

    while True:
        try:
            prompt = input_fn("Kamu > ").strip()
        except (EOFError, KeyboardInterrupt):
            stop_android_ipc()
            print("\nAgent > Sampai jumpa!")
            break

        if not prompt:
            continue

        command = prompt.lower()

        if command in {"/exit", "exit", "quit"}:
            stop_android_ipc()
            print("Agent > Sampai jumpa!")
            break

        if command == "/help":
            print(HELP)
            continue

        if command == "/android-ipc":
            print("Gunakan: /android-ipc start <verified_app_uid>")
            print("         /android-ipc status")
            print("         /android-ipc stop")
            continue

        if command.startswith("/android-ipc "):
            parts = prompt.split()
            if len(parts) == 2 and parts[1].lower() == "status":
                android_ipc_status()
            elif len(parts) == 2 and parts[1].lower() == "stop":
                stop_android_ipc()
                print("Android IPC dihentikan.")
            elif len(parts) == 3 and parts[1].lower() == "start":
                start_android_ipc(parts[2])
            else:
                print("Gunakan: /android-ipc start <verified_app_uid|status|stop>")
            continue

        if command == "/status":
            _show_status(loop, session_id)
            continue

        if command == "/history":
            _show_history(loop, session_id)
            continue

        if command in {"/clear", "/new"}:
            session_id = None
            chat_session = None
            print("Agent > Sesi baru siap. Konteks sebelumnya tidak digunakan.")
            continue

        if command == "/agents":
            try:
                _show_agents(get_orchestrator())
            except Exception:
                _show_agents()
            continue

        if command == "/failures":
            try:
                _show_failures(get_orchestrator())
            except Exception as exc:
                print("Agent > Kesalahan task:", type(exc).__name__)
            continue

        if command == "/approvals":
            try:
                _show_approvals(get_orchestrator())
            except Exception as exc:
                print("Agent > Kesalahan approval:", type(exc).__name__)
            continue

        if command.startswith("/progress "):
            task_id = prompt[10:].strip()
            if not task_id:
                print("Gunakan: /progress <task_id>")
                continue
            try:
                _show_progress(get_orchestrator(), task_id)
            except Exception as exc:
                print("Agent > Kesalahan task:", type(exc).__name__)
            continue

        if command.startswith("/result "):
            task_id = prompt[8:].strip()
            if not task_id:
                print("Gunakan: /result <task_id>")
                continue
            try:
                _show_result(get_orchestrator(), task_id)
            except Exception as exc:
                print("Agent > Kesalahan task:", type(exc).__name__)
            continue

        if command == "/tasks":
            try:
                _show_multi_tasks(get_orchestrator())
            except Exception as exc:
                print("Agent > Kesalahan task:", type(exc).__name__)
            continue

        if command.startswith("/task "):
            task_id = prompt[6:].strip()
            if not task_id:
                print("Gunakan: /task <task_id>")
                continue
            try:
                _show_multi_task(get_orchestrator(), task_id)
            except Exception as exc:
                print("Agent > Kesalahan task:", type(exc).__name__)
            continue

        if command.startswith("/cancel "):
            task_id = prompt[8:].strip()
            if not task_id:
                print("Gunakan: /cancel <task_id>")
                continue
            try:
                cancelled = get_orchestrator().cancel(task_id)
                print(
                    "Agent > Task dibatalkan."
                    if cancelled
                    else "Agent > Task tidak dapat dibatalkan."
                )
            except OrchestratorError as exc:
                print("Agent > Kesalahan pembatalan:", exc)
            continue

        if (
            command == "/multi"
            or command.startswith("/multi ")
            or command == "/run"
            or command.startswith("/run ")
        ):
            goal = (
                prompt[6:].strip()
                if command.startswith("/multi")
                else prompt[5:].strip()
            )
            if not goal:
                print("Gunakan: /multi <tujuan tugas>")
                continue

            try:
                result = get_orchestrator().submit(goal)
                _handle_multi_result(
                    get_orchestrator(),
                    result,
                    input_fn,
                )
            except OrchestratorError as exc:
                print("Agent > Kesalahan multi-agent:", exc)
            except Exception as exc:
                print("Agent > Kesalahan multi-agent:", type(exc).__name__)
            continue

        if command == "/paste":
            prompt = _read_paste(input_fn)
            if prompt is None:
                stop_android_ipc()
                print("Agent > Sampai jumpa!")
                break
            if not prompt.strip():
                continue
            # F-01: route to ChatSession (Jalur A: Natural Language)
            # - Blank lines preserved naturally by join("\n")
            # - "/help" inside paste treated as plain text
            # - Content passed entirely to ChatSession
            # - Does NOT enter AgentLoop or DecisionParser
            try:
                chat_session = get_chat_session()
                chat_session = _handle_chat_message(chat_session, prompt)
            except Exception as exc:
                print(f"Agent > Kesalahan: {type(exc).__name__}")
            continue

        # Jalur A: Chat biasa (natural language)
        # Pesan biasa yang BUKAN perintah khusus di atas masuk ke sini
        try:
            chat_session = get_chat_session()
            chat_session = _handle_chat_message(chat_session, prompt)
        except Exception as exc:
            print(f"Agent > Kesalahan: {type(exc).__name__}")


def main() -> None:
    run_chatbot()


if __name__ == "__main__":
    main()
