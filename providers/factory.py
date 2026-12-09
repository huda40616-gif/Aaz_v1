"""Factory untuk memilih provider AI."""

from runtime.config import Settings, load_settings
from providers.freellmapi import FreeLLMAPI, ProviderError
from providers.local_llm import LocalLLMProvider


def create_provider(settings: Settings | None = None):
    """Membuat provider berdasarkan konfigurasi runtime."""

    settings = settings or load_settings()

    if settings.provider == "freellmapi":
        return FreeLLMAPI(settings)

    if settings.provider == "llama_cpp":
        return LocalLLMProvider(settings)

    raise ProviderError("Provider tidak dikenal.")
