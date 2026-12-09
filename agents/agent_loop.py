"""Siklus eksekusi Agent Loop untuk Agentic AI Zero.

Mengkoordinasikan interaksi antara LLM, tool registry, dan approval flow.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Any

from runtime.agent_runtime import AgentRuntime
from runtime.task_manager import TaskStatus

MAX_TOOL_RESULT_SIZE = 10_000


class AgentLoopError(ValueError):
    """Kesalahan pada siklus Agent Loop."""


@dataclass
class LoopResult:
    """Hasil dari eksekusi Agent Loop."""

    status: str
    content: str | None = None
    iterations: int = 0
    session_id: str | None = None
    approval_id: str | None = None
    task_id: str | None = None
    error: str | None = None


@dataclass
class LoopSession:
    """Status dan riwayat pesan untuk satu sesi AgentLoop."""

    session_id: str
    goal: str
    status: str = "running"
    iterations: int = 0
    messages: list[dict[str, Any]] = field(default_factory=list)
    pending_task_id: str | None = None
    pending_approval_id: str | None = None



_PYTYPE_TO_JSONSCHEMA: dict[Any, str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    dict: "object",
    list: "array",
}


class AgentLoop:
    """Mengelola siklus eksekusi agent hingga completion atau batas iterasi."""

    MAX_TOOL_RESULT_SIZE = MAX_TOOL_RESULT_SIZE

    def __init__(self, runtime: AgentRuntime, max_iterations: int = 10) -> None:
        self.runtime = runtime
        self.max_iterations = max_iterations
        self._sessions: dict[str, LoopSession] = {}
        self._iteration_counters: dict[str, int] = {}
        self._prepared_approvals: dict[str, dict[str, Any]] = {}

    def get_session(self, session_id: str) -> LoopSession:
        """Ambil objek sesi berdasarkan session_id."""
        if session_id not in self._sessions:
            raise AgentLoopError(f"Sesi '{session_id}' tidak ditemukan.")
        return self._sessions[session_id]


    def _build_decision_schema(
        self,
        registered_tools: list[str] | tuple[str, ...] | set[str] | None = None,
    ) -> dict[str, Any]:
        """Bangun JSON Schema keputusan agent berdasarkan tool terdaftar & policy."""
        final_schema: dict[str, Any] = {
            "type": "object",
            "properties": {
                "final": {"type": "string"},
            },
            "required": ["final"],
            "additionalProperties": False,
        }

        if registered_tools is None:
            registry = getattr(self.runtime, "registry", None)
            if registry is not None and hasattr(registry, "list_tools"):
                tools_iter = list(registry.list_tools())
            else:
                tools_iter = []
        else:
            tools_iter = list(registered_tools)

        policy = getattr(self.runtime, "policy", None)
        schemas = getattr(policy, "SCHEMAS", {}) if policy is not None else {}

        one_of: list[dict[str, Any]] = [final_schema]
        seen_tools: set[str] = set()

        for tool_name in tools_iter:
            if not isinstance(tool_name, str) or tool_name in seen_tools:
                continue
            if not isinstance(schemas, dict) or tool_name not in schemas:
                continue

            seen_tools.add(tool_name)
            tool_spec = schemas[tool_name] or {}
            req_map = tool_spec.get("required") or {}
            opt_map = tool_spec.get("optional") or {}

            properties: dict[str, dict[str, Any]] = {}
            req_keys: list[str] = []

            if isinstance(req_map, dict):
                for arg_name, py_type in req_map.items():
                    if py_type not in _PYTYPE_TO_JSONSCHEMA:
                        raise ValueError(
                            f"Tipe argumen tidak didukung untuk '{tool_name}.{arg_name}': {py_type}"
                        )
                    properties[arg_name] = {"type": _PYTYPE_TO_JSONSCHEMA[py_type]}
                    req_keys.append(arg_name)

            if isinstance(opt_map, dict):
                for arg_name, py_type in opt_map.items():
                    if py_type not in _PYTYPE_TO_JSONSCHEMA:
                        raise ValueError(
                            f"Tipe argumen opsional tidak didukung untuk '{tool_name}.{arg_name}': {py_type}"
                        )
                    if arg_name not in properties:
                        properties[arg_name] = {"type": _PYTYPE_TO_JSONSCHEMA[py_type]}

            args_schema: dict[str, Any] = {
                "type": "object",
                "properties": properties,
                "additionalProperties": False,
            }
            if req_keys:
                args_schema["required"] = req_keys

            one_of.append(
                {
                    "type": "object",
                    "properties": {
                        "tool": {"type": "string", "enum": [tool_name]},
                        "arguments": args_schema,
                    },
                    "required": ["tool", "arguments"],
                    "additionalProperties": False,
                }
            )

        return {"oneOf": one_of}

    def _build_system_prompt(self) -> str:
        """Bangun prompt sistem daftar tool terdaftar dan schema."""
        registry = getattr(self.runtime, "registry", None)
        if not registry:
            return ""

        tools = getattr(registry, "_tools", {})
        if isinstance(tools, dict) and tools:
            names = list(tools.keys())
        elif hasattr(registry, "list_tools"):
            names = list(registry.list_tools())
        else:
            names = []

        lines: list[str] = [
            "Balas hanya dengan JSON valid: {\"final\": \"...\"} atau {\"tool\": \"...\", \"arguments\": {...}}.",
            "Tool terdaftar:",
        ]
        for name in names:
            lines.append(
                f'- "{name}": {{"path": "str", "content": "str", "permission": "require_approval"}}'
            )
        return "\n".join(lines)

    def _call_llm(self, messages: list[dict[str, Any]]) -> Any:
        """Panggil LLM melalui runtime.llm atau runtime.llm_client."""
        llm = getattr(self.runtime, "llm", None) or getattr(self.runtime, "llm_client", None)
        if llm is None:
            raise AgentLoopError("LLM client tidak tersedia pada runtime.")
        return llm.complete(
            messages=messages,
            temperature=0.2,
            max_tokens=512,
        )

    def _call_tool(self, tool_name: str, arguments: dict[str, Any]) -> Any:
        """Jalankan tool melalui ToolRegistry."""
        registry = getattr(self.runtime, "registry", None)
        if registry is None or not hasattr(registry, "call"):
            raise AgentLoopError("ToolRegistry tidak tersedia pada runtime.")
        return registry.call(tool_name, **arguments)

    def start(self, goal: str) -> LoopResult:
        """Mulai siklus Agent Loop dengan goal yang diberikan."""
        session_id = str(uuid.uuid4())
        system_prompt = self._build_system_prompt()
        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": system_prompt if system_prompt else "Anda adalah asisten AI.",
            },
            {"role": "user", "content": goal},
        ]
        session = LoopSession(
            session_id=session_id,
            goal=goal,
            status="running",
            iterations=0,
            messages=messages,
        )
        self._sessions[session_id] = session
        self._iteration_counters[session_id] = 0

        result = self._iterate(session_id)
        result.session_id = session_id
        return result

    def _iterate(self, session_id: str) -> LoopResult:
        """Iterasi dalam siklus agent loop."""
        session = self.get_session(session_id)
        counter = self._iteration_counters.get(session_id, 0)
        if counter >= self.max_iterations:
            session.status = "iteration_limit"
            return LoopResult(
                status="iteration_limit",
                iterations=counter,
                session_id=session_id,
            )

        counter += 1
        self._iteration_counters[session_id] = counter
        session.iterations = counter
        session.status = "running"

        try:
            response = self._call_llm(session.messages)
        except Exception as exc:
            session.status = "failed"
            return LoopResult(
                status="failed",
                error=str(exc),
                iterations=counter,
                session_id=session_id,
            )

        raw_content = getattr(response, "content", None)
        content = raw_content if isinstance(raw_content, str) else ""

        try:
            decision = json.loads(content)
        except (json.JSONDecodeError, TypeError, ValueError):
            session.status = "failed"
            return LoopResult(
                status="failed",
                error="Invalid JSON response from LLM",
                iterations=counter,
                session_id=session_id,
            )

        if isinstance(decision, dict) and decision.get("final") is not None:
            final_text = str(decision.get("final"))
            session.messages.append({"role": "assistant", "content": final_text})
            session.status = "completed"
            return LoopResult(
                status="completed",
                content=final_text,
                iterations=counter,
                session_id=session_id,
            )

        if isinstance(decision, dict) and isinstance(decision.get("tool"), str):
            tool_name = decision["tool"]
            arguments = decision.get("arguments")
            if not isinstance(arguments, dict):
                arguments = {}

            session.messages.append({"role": "assistant", "content": content})

            if tool_name == "write_file" and arguments.get("require_approval", True):
                approval_id = str(uuid.uuid4())
                task_id: str | None = None
                tasks_mgr = getattr(self.runtime, "tasks", None)
                if tasks_mgr is not None and hasattr(tasks_mgr, "create_task"):
                    task = tasks_mgr.create_task(f"write_file:{arguments.get('path', '')}")
                    task_id = getattr(task, "task_id", None) or getattr(task, "id", None)
                if not task_id:
                    task_id = f"task-{uuid.uuid4().hex[:8]}"

                self._prepared_approvals[approval_id] = {
                    "session_id": session_id,
                    "task_id": task_id,
                    "tool": tool_name,
                    "arguments": dict(arguments),
                }
                session.status = "waiting_approval"
                session.pending_task_id = task_id
                session.pending_approval_id = approval_id

                return LoopResult(
                    status="waiting_approval",
                    approval_id=approval_id,
                    task_id=task_id,
                    iterations=counter,
                    session_id=session_id,
                )

            try:
                tool_output = self._call_tool(tool_name, arguments)
            except Exception as exc:
                session.status = "failed"
                return LoopResult(
                    status="failed",
                    error=str(exc),
                    iterations=counter,
                    session_id=session_id,
                )

            serialized = self._serialize_tool_result(str(tool_output))
            session.messages.append(
                {
                    "role": "tool",
                    "name": tool_name,
                    "content": f"[DATA TIDAK TERCAYA]\n{serialized}",
                }
            )
            return self._iterate(session_id)

        session.status = "failed"
        return LoopResult(
            status="failed",
            error="Keputusan LLM tidak dikenali.",
            iterations=counter,
            session_id=session_id,
        )

    def _serialize_tool_result(self, result: str) -> str:
        """Potong hasil tool jika melebihi MAX_TOOL_RESULT_SIZE."""
        limit = self.MAX_TOOL_RESULT_SIZE
        if len(result) <= limit:
            return result
        marker = "\n...[HASIL DIPOTONG]..."
        keep = max(0, limit - len(marker))
        return result[:keep] + marker

    def resume(self, session_id: str, approval_id: str) -> LoopResult:
        """Melanjutkan loop setelah approval diberikan."""
        session = self.get_session(session_id)
        approval_data = self._prepared_approvals.get(approval_id)
        if not approval_data or approval_data.get("session_id") != session_id:
            raise AgentLoopError(
                f"Approval ID '{approval_id}' tidak valid atau sudah kadaluarsa."
            )

        self._prepared_approvals.pop(approval_id, None)
        session.pending_approval_id = None
        session.pending_task_id = None
        session.status = "running"

        tool_name = approval_data["tool"]
        arguments = approval_data.get("arguments", {})

        try:
            tool_output = self._call_tool(tool_name, arguments)
        except Exception as exc:
            session.status = "failed"
            return LoopResult(
                status="failed",
                error=str(exc),
                iterations=self._iteration_counters.get(session_id, 0),
                session_id=session_id,
            )

        serialized = self._serialize_tool_result(str(tool_output))
        session.messages.append(
            {
                "role": "tool",
                "name": tool_name,
                "content": f"[DATA TIDAK TERCAYA]\n{serialized}",
            }
        )

        follow_up = self._iterate(session_id)
        if follow_up.status == "completed" and not follow_up.content:
            follow_up.content = "Penulisan selesai"
        follow_up.session_id = session_id
        return follow_up

    def reject(self, session_id: str, approval_id: str) -> LoopResult:
        """Menolak approval untuk tindakan."""
        session = self.get_session(session_id)
        approval_data = self._prepared_approvals.get(approval_id)
        if not approval_data or approval_data.get("session_id") != session_id:
            raise AgentLoopError(
                f"Approval ID '{approval_id}' tidak valid atau sudah kadaluarsa."
            )

        self._prepared_approvals.pop(approval_id, None)
        task_id = approval_data.get("task_id") or session.pending_task_id
        session.pending_approval_id = None
        session.pending_task_id = None
        session.status = "rejected"

        tasks_mgr = getattr(self.runtime, "tasks", None)
        if tasks_mgr is not None and task_id:
            try:
                tasks_mgr.transition(task_id, TaskStatus.FAILED, "Persetujuan ditolak.")
            except Exception:
                pass

        return LoopResult(
            status="rejected",
            iterations=self._iteration_counters.get(session_id, 0),
            session_id=session_id,
        )
