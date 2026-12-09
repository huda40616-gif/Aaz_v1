"""Pusat registrasi dan pemanggilan tool Agentic AI Zero."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from runtime.cancellation import CancellationToken
from tools.filesystem import FileSystemTools


class ToolError(ValueError):
    """Kesalahan pemanggilan tool."""


class ToolRegistry:
    """Mendaftarkan dan menjalankan tool yang tersedia."""

    def __init__(self) -> None:
        self._tools: dict[str, Callable[..., Any]] = {}
        self._cancellable: set[str] = set()

    def register(
        self,
        name: str,
        handler: Callable[..., Any],
        *,
        supports_cancellation: bool = False,
    ) -> None:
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

    def call(
        self,
        name: str,
        *,
        cancellation: CancellationToken | None = None,
        **arguments: Any,
    ) -> Any:
        handler = self._tools.get(name)

        if handler is None:
            raise ToolError(f"Tool tidak dikenal: {name}")

        if cancellation is not None and name in self._cancellable:
            cancellation.check()
            result = handler(**arguments, cancellation=cancellation)
        else:
            result = handler(**arguments)

        if isinstance(result, Path):
            return str(result)

        return result

    def supports_cancellation(self, name: str) -> bool:
        return name in self._cancellable

    def list_tools(self) -> list[str]:
        return sorted(self._tools)


def create_default_registry(
    workspace: Path | str | None = None,
) -> ToolRegistry:
    """Mendaftarkan tool filesystem yang terbatas pada workspace."""
    filesystem = FileSystemTools(workspace)
    registry = ToolRegistry()

    registry.register(
        "read_file",
        filesystem.read_file,
        supports_cancellation=True,
    )
    registry.register(
        "write_file",
        filesystem.write_file,
        supports_cancellation=True,
    )
    registry.register(
        "edit_file",
        filesystem.edit_file,
        supports_cancellation=True,
    )
    registry.register(
        "create_directory",
        filesystem.create_directory,
        supports_cancellation=True,
    )
    registry.register(
        "list_directory",
        filesystem.list_directory,
        supports_cancellation=True,
    )

    return registry
