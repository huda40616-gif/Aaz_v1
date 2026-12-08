"""Antarmuka LLM untuk digunakan oleh Agent Runtime."""

import inspect
from typing import Any, Optional

from providers.factory import create_provider


def _supports_response_format(provider) -> bool:
    """Cek apakah provider.complete menerima parameter response_format."""
    try:
        params = inspect.signature(provider.complete).parameters
    except (TypeError, ValueError, AttributeError):
        return False

    if "response_format" in params:
        return True

    # Provider dengan **kwargs (mis. unittest.Mock) secara eksplisit menerima
    # keyword apa pun, termasuk response_format. Provider lama dengan daftar
    # parameter tertutup tetap ditolak.
    return any(
        parameter.kind is inspect.Parameter.VAR_KEYWORD
        for parameter in params.values()
    )


class LLMClient:
    """Menghubungkan runtime dengan provider AI."""

    def __init__(
        self,
        provider=None,
        model: str | None = None,
    ) -> None:
        self.provider = provider or create_provider()
        self.model = (
            model or __import__("os").getenv("AAZ_MODEL", "auto")
        ).strip()

        if not self.model:
            raise ValueError("Model AI tidak boleh kosong.")

    def complete(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.2,
        max_tokens: int = 512,
        response_format: Optional[dict[str, Any]] = None,
    ):
        """Mengirim pesan ke provider dan menerima jawaban.

        Parameter response_format opsional. Jika diberikan, akan dita
        validasi bahwa provider yang aktif mendukung constrained generation
        sebelum dikirim ke provider. Pemanggilan lama tanpa response_format
        tetap bekerja.
        """

        if not isinstance(messages, list) or not messages:
            raise ValueError("Messages tidak boleh kosong.")

        if not isinstance(max_tokens, int) or max_tokens < 1:
            raise ValueError("Max tokens harus berupa integer positif.")

        if response_format is not None:
            if not isinstance(response_format, dict):
                raise ValueError(
                    "response_format harus berupa dictionary atau None."
                )
            # Cek apakah provider mendukung response_format
            if not _supports_response_format(self.provider):
                raise ValueError(
                    "Provider aktif tidak mendukung constrained generation "
                    "(response_format)."
                )

        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format is not None:
            kwargs["response_format"] = response_format

        return self.provider.complete(**kwargs)