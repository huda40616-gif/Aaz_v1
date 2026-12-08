"""Pusat registrasi dan pemanggilan tool Agentic AI Zero."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from agents.process_writer import ProcessWriter
from agents.writer import WriterError
from runtime.cancellation import CancellationToken
from tools.filesystem import FileSystemTools


class ToolError(ValueError):
    """Kesalahan pemanggilan tool."""


class ToolRegistry:
    """Mendaftarkan dan menjalankan tool yang tersedia."""

    def __init__(self) -> None:
        self._tools: dict[str, Callable[..., Any]] = {}
        self._cancellable: set[str] = set()
        self._task_aware: set[str] = set()
        self._frozen = False
        self._runtime_token: object | None = None

    def register(
        self,
        name: str,
        handler: Callable[..., Any],
        *,
        supports_cancellation: bool = False,
        supports_task_id: bool = False,
    ) -> None:
        if self._frozen:
            raise ToolError(
                "Registry sudah dikunci oleh Runtime; tool tidak dapat ditambah."
            )
        name = name.strip()

        if not name or not name.replace("_", "").isalnum():
            raise ToolError("Nama tool tidak valid.")

        if not callable(handler):
            raise ToolError("Handler tool harus dapat dipanggil.")

        if name in self._tools:
            raise ToolError("Nama tool sudah terdaftar.")

        self._tools[name] = handler

        if supports_cancellation:
            self._cancellable.add(name)
        if supports_task_id:
            self._task_aware.add(name)

    def freeze(self) -> None:
        """Permanently stop registration after Runtime construction."""
        self._frozen = True

    def _bind_runtime(self) -> object:
        """Bind this registry to exactly one AgentRuntime instance."""
        if self._runtime_token is not None:
            raise ToolError("Registry sudah terikat ke Runtime lain.")
        token = object()
        self._runtime_token = token
        self._frozen = True
        return token

    def call(
        self,
        name: str,
        *,
        runtime_token: object | None = None,
        cancellation: CancellationToken | None = None,
        task_id: str | None = None,
        approval_id: str | None = None,
        **arguments: Any,
    ) -> Any:
        if (
            self._runtime_token is None
            or runtime_token is not self._runtime_token
        ):
            raise ToolError(
                "Pemanggilan tool harus melalui AgentRuntime."
            )

        handler = self._tools.get(name)

        if handler is None:
            raise ToolError(f"Tool tidak dikenal: {name}")

        if cancellation is not None and name in self._cancellable:
            cancellation.check()
            call_arguments = {**arguments, "cancellation": cancellation}
        else:
            call_arguments = dict(arguments)

        if name in self._task_aware:
            call_arguments["task_id"] = task_id
            call_arguments["approval_id"] = approval_id

        result = handler(**call_arguments)

        if isinstance(result, Path):
            return str(result)

        return result

    def supports_cancellation(self, name: str) -> bool:
        return name in self._cancellable

    def list_tools(self) -> list[str]:
        return sorted(self._tools)


def create_default_registry(
    workspace: Path | str | None = None,
    *,
    audit: Any | None = None,
) -> ToolRegistry:
    """Daftarkan tool baca dan Writer CREATE-only dalam workspace.

    Semua tool tulis langsung milik FileSystemTools sengaja tidak didaftarkan:
    default runtime hanya boleh membuat file melalui Writer.
    """
    filesystem = FileSystemTools(workspace)
    if audit is None:
        raise ToolError("Audit wajib tersedia untuk default registry.")
    writer = ProcessWriter(filesystem.workspace, audit=audit)
    registry = ToolRegistry()

    def write_file(
        *,
        path: str,
        content: str,
        cancellation: CancellationToken | None = None,
        task_id: str | None = None,
        approval_id: str | None = None,
    ) -> dict[str, Any]:
        if not task_id:
            raise ToolError("write_file memerlukan Task ID dari runtime.")

        try:
            receipt = writer.create(
                target_id=task_id,
                path=path,
                content=content,
                cancellation=cancellation,
                task_id=task_id,
                approval_id=approval_id,
            )
        except WriterError as exc:
            raise ToolError(str(exc)) from None

        return {
            "target_id": receipt.target_id,
            "path": receipt.relative_path,
            "bytes_written": receipt.bytes_written,
            "sha256": receipt.sha256,
        }

    registry.register(
        "read_file",
        filesystem.read_file,
        supports_cancellation=True,
    )
    registry.register(
        "write_file",
        write_file,
        supports_cancellation=True,
        supports_task_id=True,
    )
    registry.register(
        "list_directory",
        filesystem.list_directory,
        supports_cancellation=True,
    )

    registry.freeze()
    return registry
