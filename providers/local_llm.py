"""Provider llama.cpp lokal melalui HTTP loopback."""

import http.client
import ipaddress
import json
import socket
from typing import Any, Optional
from urllib.parse import urlsplit

from providers.freellmapi import ProviderError, ProviderResponse
from runtime.config import Settings

MAX_RESPONSE_BYTES = 8 * 1024 * 1024


def _parse_loopback_endpoint(base_url: str) -> tuple[str, int, str]:
    """Validasi endpoint numerik loopback sebelum koneksi dibuat."""

    if not isinstance(base_url, str) or not base_url:
        raise ProviderError("Endpoint llama.cpp tidak valid.")

    try:
        parsed = urlsplit(base_url)
        host = parsed.hostname
        port = parsed.port if parsed.port is not None else 80
        # Resolve hostname to IP for loopback check;
        # no localhost normalization - reject to stay fail-closed against DNS rebinding
        address = ipaddress.ip_address(host) if host else None
    except ValueError:
        raise ProviderError("Endpoint llama.cpp tidak valid.") from None

    path = "/v1/chat/completions"
    if parsed.path in {"/v1", "/v1/"}:
        path = "/chat/completions"

    if (
        parsed.scheme != "http"
        or address is None
        or not address.is_loopback
        or not 1 <= port <= 65535
        or "%" in host
        or "@" in parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or "?" in base_url
        or "#" in base_url
        or parsed.path not in {"", "/", "/v1", "/v1/"}
    ):
        raise ProviderError("Endpoint llama.cpp harus berupa URL HTTP loopback.")

    return host, port, path


class LocalLLMProvider:
    """Klien non-streaming untuk endpoint OpenAI-compatible llama-server."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings(provider="llama_cpp")
        self._host, self._port, self._path = _parse_loopback_endpoint(
            self.settings.local_base_url
        )

    def complete(
        self,
        model: str,
        messages: list[dict[str, Any]],
        temperature: float = 0.2,
        max_tokens: int = 512,
        response_format: Optional[dict[str, Any]] = None,
    ) -> ProviderResponse:
        """Kirim chat completion hanya ke alamat loopback tervalidasi."""

        if not isinstance(model, str) or not model.strip():
            raise ProviderError("Nama model wajib diisi.")

        if not isinstance(messages, list) or not messages:
            raise ProviderError("Messages harus berupa list yang tidak kosong.")

        if not all(isinstance(item, dict) for item in messages):
            raise ProviderError("Setiap message harus berupa dictionary.")

        if (
            not isinstance(temperature, (int, float))
            or isinstance(temperature, bool)
            or not 0 <= temperature <= 2
        ):
            raise ProviderError("Temperature harus antara 0 dan 2.")

        if (
            not isinstance(max_tokens, int)
            or isinstance(max_tokens, bool)
            or max_tokens < 1
        ):
            raise ProviderError("Max_tokens harus berupa integer positif.")

        if response_format is not None:
            if not isinstance(response_format, dict):
                raise ProviderError(
                    "response_format harus berupa dictionary atau None."
                )

        payload = {
            "model": model.strip(),
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }

        if response_format is not None:
            # llama.cpp 1.1.0 menerima response_format dalam format OpenAI:
            # {"type": "json_schema", "json_schema": <schema>}
            # Namun juga mendukung schema langsung untuk kompatibilitas mundur.
            # Coba format terlebih dahulu, jika gagal parser akan menolak JSON-nya.
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "decision_schema",
                    "schema": response_format,
                },
            }

        try:
            body = json.dumps(payload).encode("utf-8")
        except (TypeError, ValueError):
            raise ProviderError("Request llama.cpp tidak valid.") from None

        connection = http.client.HTTPConnection(
            self._host,
            self._port,
            timeout=self.settings.timeout_seconds,
        )

        try:
            connection.request(
                "POST",
                self._path,
                body=body,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
            )
            response = connection.getresponse()
            if not 200 <= response.status < 300:
                raise ProviderError(
                    f"llama-server mengembalikan HTTP {response.status}."
                )
            raw_body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw_body) > MAX_RESPONSE_BYTES:
                raise ProviderError("Respons llama-server melebihi batas.")
        except ProviderError:
            raise
        except (TimeoutError, socket.timeout):
            raise ProviderError("Request ke llama-server timeout.") from None
        except (OSError, http.client.HTTPException):
            raise ProviderError(
                "Tidak dapat terhubung ke llama-server lokal."
            ) from None
        finally:
            try:
                connection.close()
            except OSError:
                pass

        return self._parse_response(raw_body, model)

    @staticmethod
    def _parse_response(raw_body: bytes, requested_model: str) -> ProviderResponse:
        try:
            data = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            raise ProviderError("Respons llama-server bukan JSON valid.") from None

        if not isinstance(data, dict):
            raise ProviderError("Format respons llama-server tidak valid.")

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderError("Respons llama-server tidak memiliki choices.")

        choice = choices[0]
        if not isinstance(choice, dict):
            raise ProviderError("Format choice llama-server tidak valid.")

        message = choice.get("message")
        if not isinstance(message, dict):
            raise ProviderError("Respons llama-server tidak memiliki message.")

        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("llama-server tidak mengembalikan content.")

        response_model = data.get("model")
        if response_model is not None and not isinstance(response_model, str):
            raise ProviderError("Field model pada respons tidak valid.")

        finish_reason = choice.get("finish_reason")
        if finish_reason is not None and not isinstance(finish_reason, str):
            raise ProviderError("Field finish_reason pada respons tidak valid.")

        usage = data.get("usage")
        if usage is not None and not isinstance(usage, dict):
            raise ProviderError("Field usage pada respons tidak valid.")

        request_id = data.get("id")
        if request_id is not None and not isinstance(request_id, str):
            raise ProviderError("Field id pada respons tidak valid.")

        return ProviderResponse(
            content=content,
            model=response_model or requested_model,
            finish_reason=finish_reason,
            usage=usage,
            request_id=request_id,
        )
