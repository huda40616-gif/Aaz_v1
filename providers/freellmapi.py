"""Adapter OpenAI-compatible untuk FreeLLMAPI."""

import json
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from runtime.config import Settings, load_settings


class ProviderError(RuntimeError):
    """Kesalahan komunikasi dengan provider."""


@dataclass(frozen=True, slots=True)
class ProviderResponse:
    content: str
    model: str | None
    finish_reason: str | None
    usage: dict[str, Any] | None
    request_id: str | None


class FreeLLMAPI:
    """Klien chat completion untuk FreeLLMAPI."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or load_settings()

    def complete(
        self,
        model: str,
        messages: list[dict[str, Any]],
        temperature: float | None = None,
        top_p: float | None = None,
        max_tokens: int | None = None,
    ) -> ProviderResponse:
        """Mengirim percakapan dan mengambil jawaban teks."""

        if not self.settings.api_key:
            raise ProviderError(
                "API key belum tersedia di environment."
            )

        if not isinstance(model, str) or not model.strip():
            raise ProviderError("Nama model wajib diisi.")

        if not isinstance(messages, list) or not messages:
            raise ProviderError("Messages harus berupa list yang tidak kosong.")

        if not all(isinstance(item, dict) for item in messages):
            raise ProviderError("Setiap message harus berupa dictionary.")

        payload: dict[str, Any] = {
            "model": model.strip(),
            "messages": messages,
            "stream": False,
        }

        if temperature is not None:
            if not 0 <= temperature <= 2:
                raise ProviderError("Temperature harus antara 0 dan 2.")
            payload["temperature"] = temperature

        if top_p is not None:
            if not 0 <= top_p <= 1:
                raise ProviderError("Top_p harus antara 0 dan 1.")
            payload["top_p"] = top_p

        if max_tokens is not None:
            if not isinstance(max_tokens, int) or max_tokens < 1:
                raise ProviderError("Max_tokens harus berupa integer positif.")
            payload["max_tokens"] = max_tokens

        url = self.settings.base_url.rstrip("/") + "/chat/completions"

        request = Request(
            url=url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.settings.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )

        try:
            with urlopen(
                request,
                timeout=self.settings.timeout_seconds,
            ) as response:
                raw_body = response.read()

        except HTTPError as exc:
            raise ProviderError(
                f"FreeLLMAPI mengembalikan HTTP {exc.code}."
            ) from None

        except (URLError, TimeoutError, OSError):
            raise ProviderError(
                "Tidak dapat terhubung ke FreeLLMAPI atau koneksi timeout."
            ) from None

        try:
            data = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ProviderError(
                "Respons FreeLLMAPI bukan JSON yang valid."
            ) from None

        if not isinstance(data, dict):
            raise ProviderError("Format respons FreeLLMAPI tidak valid.")

        if isinstance(data.get("error"), dict):
            raise ProviderError(
                "FreeLLMAPI mengembalikan respons error."
            )

        choices = data.get("choices")

        if not isinstance(choices, list) or not choices:
            raise ProviderError(
                "Respons tidak memiliki pilihan jawaban."
            )

        first_choice = choices[0]

        if not isinstance(first_choice, dict):
            raise ProviderError("Format pilihan jawaban tidak valid.")

        message = first_choice.get("message")

        if not isinstance(message, dict):
            raise ProviderError("Respons tidak memiliki message.")

        content = message.get("content")

        if not isinstance(content, str):
            raise ProviderError(
                "Model tidak mengembalikan jawaban teks."
            )

        usage = data.get("usage")
        if not isinstance(usage, dict):
            usage = None

        response_model = data.get("model")
        if not isinstance(response_model, str):
            response_model = None

        finish_reason = first_choice.get("finish_reason")
        if not isinstance(finish_reason, str):
            finish_reason = None

        request_id = data.get("execution_id") or data.get("id")
        if not isinstance(request_id, str):
            request_id = None

        return ProviderResponse(
            content=content,
            model=response_model,
            finish_reason=finish_reason,
            usage=usage,
            request_id=request_id,
        )
