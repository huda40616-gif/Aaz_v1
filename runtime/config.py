"""Konfigurasi utama Agentic AI Zero."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ConfigError(ValueError):
    """Kesalahan konfigurasi runtime."""


@dataclass(frozen=True, slots=True)
class Settings:
    provider: str = "freellmapi"
    base_url: str = "http://127.0.0.1:3001/v1"
    local_base_url: str = "http://127.0.0.1:8080"
    timeout_seconds: int = 300
    max_iterations: int = 5
    log_level: str = "INFO"
    workspace: Path = PROJECT_ROOT / "workspace"
    database: Path = PROJECT_ROOT / "data" / "agentic_ai_zero.sqlite3"
    api_key: str | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls) -> "Settings":
        provider = os.getenv("AAZ_PROVIDER", "freellmapi").lower()

        if provider not in {"freellmapi", "llama_cpp"}:
            raise ConfigError("Provider tidak dikenal.")

        base_url = "http://127.0.0.1:3001/v1"
        local_base_url = "http://127.0.0.1:8080"
        api_key = None

        if provider == "freellmapi":
            base_url = os.getenv("AAZ_BASE_URL", base_url).rstrip("/")
            parsed = urlsplit(base_url)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
            ):
                raise ConfigError("Format base URL tidak valid.")
            api_key = os.getenv("FREELLMAPI_API_KEY") or None
        else:
            local_base_url = os.getenv(
                "LLAMA_CPP_BASE_URL",
                local_base_url,
            ).rstrip("/")

        try:
            timeout = int(os.getenv("AAZ_TIMEOUT_SECONDS", "300"))
            iterations = int(os.getenv("AAZ_MAX_ITERATIONS", "5"))
        except ValueError:
            raise ConfigError("Timeout dan iterasi harus berupa angka.") from None

        if not 1 <= timeout <= 3600:
            raise ConfigError("Timeout harus antara 1 dan 3600 detik.")

        if not 1 <= iterations <= 20:
            raise ConfigError("Iterasi harus antara 1 dan 20.")

        log_level = os.getenv("AAZ_LOG_LEVEL", "INFO").upper()
        if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
            raise ConfigError("Log level tidak valid.")

        workspace = Path(
            os.getenv("AAZ_WORKSPACE", str(PROJECT_ROOT / "workspace"))
        ).expanduser()

        database = Path(
            os.getenv(
                "AAZ_DATABASE",
                str(PROJECT_ROOT / "data" / "agentic_ai_zero.sqlite3"),
            )
        ).expanduser()

        if not workspace.is_absolute() or not database.is_absolute():
            raise ConfigError("Workspace dan database harus path absolut.")

        return cls(
            provider=provider,
            base_url=base_url,
            local_base_url=local_base_url,
            timeout_seconds=timeout,
            max_iterations=iterations,
            log_level=log_level,
            workspace=workspace,
            database=database,
            api_key=api_key,
        )


def load_settings() -> Settings:
    """Memuat dan memvalidasi konfigurasi."""
    return Settings.from_env()
