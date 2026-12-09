"""Provider Registry — Mendaftarkan dan melacak metadata provider AI.

Modul ini menyediakan struktur tercentral untuk mencatat identitas provider,
kemampuan, status kesehatan, status kuota, serta prioritas routing. Tidak
melakukan koneksi jaringan atau inference; hanya mengelola metadata dan
status yang dikonfigurasi/ditrackir.

Bersifat thread-safe menggunakan threading.Lock().
"""

import threading
from enum import Enum
from typing import Any, Dict, List, Optional, Set

from security.health_monitor import HealthStatus


class QuotaStatus(str, Enum):
    """Status kuota provider AI."""

    QUOTA_AVAILABLE = "quota_available"
    QUOTA_EXHAUSTED = "quota_exhausted"
    QUOTA_UNKNOWN = "quota_unknown"


class ProviderInfo:
    """Metadata lengkap satu provider terdaftar."""

    __slots__ = (
        "provider_id",
        "provider_name",
        "enabled",
        "priority",
        "model_id",
        "capabilities",
        "endpoint",
        "health_status",
        "quota_status",
        "quota_limit",
        "quota_usage",
        "cooldown_until",
        "last_checked",
        "source",
        "failure_count",
        "last_error_type",
        "last_error_metadata",
    )

    def __init__(
        self,
        provider_id: str,
        provider_name: str,
        *,
        enabled: bool = True,
        priority: int = 0,
        model_id: Optional[str] = None,
        capabilities: Optional[Set[str]] = None,
        endpoint: Optional[str] = None,
        failure_count: int = 0,
        last_error_type: str = "",
        last_error_metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.provider_id = provider_id
        self.provider_name = provider_name
        self.enabled = enabled
        self.priority = priority
        self.model_id = model_id
        self.capabilities = capabilities if capabilities is not None else set()
        self.endpoint = endpoint
        self.health_status = HealthStatus.UNKNOWN
        self.quota_status = QuotaStatus.QUOTA_UNKNOWN
        self.quota_limit: Optional[int] = None
        self.quota_usage = 0
        self.cooldown_until: Optional[float] = None
        self.last_checked: float = 0.0
        self.source: str = "registry"  # "registry", "config", "manual"
        self.failure_count = failure_count
        self.last_error_type = last_error_type
        self.last_error_metadata: Dict[str, Any] = last_error_metadata or {}


class ProviderRegistry:
    """Mendaftarkan dan melacak metadata provider AI.

    Mengelola daftar provider dengan thread-safe operations.
    Setiap operasi memperoleh lock internal sebelum mengubah state.
    """

    def __init__(self) -> None:
        self._providers: Dict[str, ProviderInfo] = {}
        self._lock = threading.Lock()

    # ---- Registration ----

    def register_provider(
        self,
        provider_id: str,
        provider_name: str,
        *,
        enabled: bool = True,
        priority: int = 0,
        model_id: Optional[str] = None,
        capabilities: Optional[Set[str]] = None,
        endpoint: Optional[str] = None,
        failure_count: int = 0,
        last_error_type: str = "",
        last_error_metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Daftar provider baru ke registry.

        Args:
            provider_id: Identifier unik (contoh: "freellmapi", "llama_cpp")
            provider_name: Nama human-readable
            enabled: Apakah provider diaktifkan untuk routing
            priority: Urutan Prioritas (nilai lebih rendah = lebih tinggi priority)
            model_id: ID model (contoh: "llama-2-7b")
            capabilities: Set kemampuan (contoh: {"chat", "completion"})
            endpoint: Endpoint URL (opsional, untuk reference)
            failure_count: Jumlah kegagalan sebelumnya (default 0)
            last_error_type: Tipe error terakhir (default "")
            last_error_metadata: Metadata error terakhir (default {})
        """
        with self._lock:
            info = ProviderInfo(
                provider_id=provider_id,
                provider_name=provider_name,
                enabled=enabled,
                priority=priority,
                model_id=model_id,
                capabilities=capabilities or set(),
                endpoint=endpoint,
                failure_count=failure_count,
                last_error_type=last_error_type,
                last_error_metadata=last_error_metadata,
            )
            self._providers[provider_id] = info

    # ---- Query ----

    def list_providers(self) -> List[ProviderInfo]:
        """Daftar semua provider yang terdaftar.

        Returns:
            List[ProviderInfo] — Copy tidak bisa dimodifikasi daftar provider.
        """
        with self._lock:
            return [info for info in self._providers.values()]

    def get_provider(self, provider_id: str) -> Optional[ProviderInfo]:
        """Dapatkan info provider berdasarkan ID.

        Args:
            provider_id: ID provider yang dicari

        Returns:
            ProviderInfo or None
        """
        with self._lock:
            return self._providers.get(provider_id)

    def provider_exists(self, provider_id: str) -> bool:
        """Cek apakah provider terdaftar.

        Args:
            provider_id: ID provider

        Returns:
            bool: True jika terdaftar
        """
        with self._lock:
            return provider_id in self._providers

    # ---- Health Status ----

    def set_provider_health(
        self, provider_id: str, status: HealthStatus, *, timestamp: Optional[float] = None
    ) -> None:
        """Set status kesehatan provider.

        Args:
            provider_id: ID provider
            status: Status kesehatan baru
            timestamp: Timestamp opsional; sekarang digunakan jika tidak ada
        """
        with self._lock:
            info = self._providers.get(provider_id)
            if info is None:
                return  # Diam jika tidak dikenal (bukan error; biarkan caller log)
            info.health_status = status
            info.last_checked = timestamp or __import__("time").time()

    def get_provider_health(self, provider_id: str) -> tuple[HealthStatus, float]:
        """Dapatkan status kesehatan dan timestamp check.

        Returns:
            (HealthStatus, float) - (status, timestamp_epoch)
        """
        with self._lock:
            info = self._providers.get(provider_id)
            if info is None:
                return HealthStatus.UNKNOWN, 0.0
            return info.health_status, info.last_checked

    def mark_healthy(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai SEHAT."""
        self.set_provider_health(provider_id, HealthStatus.HEALTHY, timestamp=timestamp)

    def mark_rate_limited(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai RATE_LIMITED."""
        self.set_provider_health(provider_id, HealthStatus.RATE_LIMITED, timestamp=timestamp)

    def mark_quota_exhausted(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai QUOTA_EXHAUSTED."""
        self.set_provider_health(provider_id, HealthStatus.QUOTA_EXHAUSTED, timestamp=timestamp)

    def mark_auth_failed(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai AUTH_FAILED."""
        self.set_provider_health(provider_id, HealthStatus.AUTH_FAILED, timestamp=timestamp)

    def mark_unavailable(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai UNAVAILABLE."""
        self.set_provider_health(provider_id, HealthStatus.UNAVAILABLE, timestamp=timestamp)

    def mark_timeout(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai TIMEOUT."""
        self.set_provider_health(provider_id, HealthStatus.TIMEOUT, timestamp=timestamp)

    def mark_disabled(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai DISABLED."""
        self.set_provider_health(provider_id, HealthStatus.DISABLED, timestamp=timestamp)

    def mark_unknown(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai UNKNOWN."""
        self.set_provider_health(provider_id, HealthStatus.UNKNOWN, timestamp=timestamp)

    # ---- Quota Status ----

    def set_provider_quota(
        self,
        provider_id: str,
        status: QuotaStatus,
        *,
        limit: Optional[int] = None,
        usage: int = 0,
        timestamp: Optional[float] = None,
    ) -> None:
        """Set status kuota provider.

        Args:
            provider_id: ID provider
            status: Status kuota (QUOTA_AVAILABLE, QUOTA_EXHAUSTED, QUOTA_UNKNOWN)
            limit: Batas kuota known (None = tidak diketahui)
            usage: Penggunaan saat ini (hanya untuk referensi)
            timestamp: Timestamp opsional
        """
        with self._lock:
            info = self._providers.get(provider_id)
            if info is None:
                return  # Diam jika tidak dikenal
            info.quota_status = status
            info.quota_limit = limit
            info.quota_usage = max(0, usage)
            info.last_checked = timestamp or __import__("time").time()

    def get_provider_quota(
        self, provider_id: str
    ) -> tuple[QuotaStatus, Optional[int], int]:
        """Dapatkan status kuota, limit, dan usage.

        Returns:
            (QuotaStatus, Optional[int], int) - (status, limit, usage)
        """
        with self._lock:
            info = self._providers.get(provider_id)
            if info is None:
                return QuotaStatus.QUOTA_UNKNOWN, None, 0
            return info.quota_status, info.quota_limit, info.quota_usage

    def set_quota_available(self, provider_id: str, limit: int, *, timestamp: Optional[float] = None) -> None:
        """Katakan kuota tersedia dengan limit tertentu."""
        self.set_provider_quota(provider_id, QuotaStatus.QUOTA_AVAILABLE, limit=limit, usage=0, timestamp=timestamp)

    def set_quota_exhausted(self, provider_id: str, *, usage: int = 0, timestamp: Optional[float] = None) -> None:
        """Katakan kuota telah habis."""
        self.set_provider_quota(provider_id, QuotaStatus.QUOTA_EXHAUSTED, limit=None, usage=usage, timestamp=timestamp)

    def set_quota_unknown(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Katakan info kuota tidak dikenal."""
        self.set_provider_quota(provider_id, QuotaStatus.QUOTA_UNKNOWN, limit=None, usage=0, timestamp=timestamp)

    # ---- Error Tracking ----

    def set_provider_error(
        self,
        provider_id: str,
        error_type: str,
        error_metadata: Optional[Dict[str, Any]] = None,
        *,
        timestamp: Optional[float] = None,
    ) -> None:
        """Catat error yang terjadi pada provider.

        Args:
            provider_id: ID provider
            error_type: Tipe error (sebagai string, akan dikonversi ke ErrorClassification)
            error_metadata: Metadata error tambahan (optional)
            timestamp: Timestamp opsional
        """
        from security.error_classification import classify_error

        with self._lock:
            info = self._providers.get(provider_id)
            if info is None:
                return  # Diam jika tidak dikenal

            # Klasifikasi error
            classification, retryability, fallback_eligibility, metadata = classify_error(
                error_type, error_metadata, provider_status=info.quota_status
            )

            # Update metadata provider
            info.failure_count += 1
            info.last_error_type = error_type
            info.last_error_metadata = metadata

            # Set cooldown berdasarkan tipe error (default 30 detik untuk rate limit)
            cooldown_map = {
                "rate_limit": 30,
                "quota_exhausted": 120,
                "timeout": 15,
                "network_unavailable": 30,
                "provider_unavailable": 30,
            }
            error_lower = error_type.lower().replace(" ", "_").replace("-", "_")
            cooldown_seconds = cooldown_map.get(error_lower, 30)

            if cooldown_seconds > 0:
                import time
                info.cooldown_until = (timestamp or time.time()) + cooldown_seconds
                info.last_checked = info.cooldown_until

    # ---- Enabled State ----

    def set_provider_enabled(self, provider_id: str, enabled: bool, *, timestamp: Optional[float] = None) -> None:
        """Aktifkan atau nonaktifkan provider untuk routing."""
        with self._lock:
            info = self._providers.get(provider_id)
            if info is None:
                return
            info.enabled = enabled
            info.last_checked = timestamp or __import__("time").time()

    def is_provider_enabled(self, provider_id: str) -> bool:
        """Cek apakah provider diaktifkan untuk routing."""
        with self._lock:
            info = self._providers.get(provider_id)
            if info is None:
                return False
            return info.enabled

    def mark_provider_enabled(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Aktifkan provider."""
        self.set_provider_enabled(provider_id, True, timestamp=timestamp)

    def mark_provider_disabled(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Nonaktifkan provider."""
        self.set_provider_enabled(provider_id, False, timestamp=timestamp)

    # ---- Cooldown ----

    def set_cooldown(self, provider_id: str, seconds: float, *, timestamp: Optional[float] = None) -> None:
        """Set cooldown period untuk provider setelah kegagalan/rate limit."""
        with self._lock:
            info = self._providers.get(provider_id)
            if info is None:
                return
            import time
            info.cooldown_until = (timestamp or time.time()) + seconds
            info.last_checked = info.cooldown_until

    def get_cooldown_until(self, provider_id: str) -> Optional[float]:
        """Dapatkan waktu cooldown berakhir (epoch float), atau None jika tidak ada."""
        with self._lock:
            info = self._providers.get(provider_id)
            if info is None:
                return None
            return info.cooldown_until

    def is_in_cooldown(self, provider_id: str, *, check_time: Optional[float] = None) -> bool:
        """Cek apakah provider sedang dalam masa cooldown."""
        import time
        deadline = self.get_cooldown_until(provider_id)
        if deadline is None:
            return False
        now = check_time or time.time()
        return now < deadline

    # ---- Utility ----

    def get_enabled_providers_by_priority(self) -> List[ProviderInfo]:
        """Daftar provider yang diaktifkan, diurutkan berdasarkan priority (rendah = tinggi)."""
        with self._lock:
            enabled = [
                info
                for info in self._providers.values()
                if info.enabled
            ]
            return sorted(enabled, key=lambda i: i.priority)

    def get_providers_by_capability(self, capability: str) -> List[ProviderInfo]:
        """Dapatkan semua provider yang mendukung capability tertentu."""
        with self._lock:
            return [
                info
                for info in self._providers.values()
                if capability in info.capabilities
            ]

    def get_healthy_providers(self) -> List[ProviderInfo]:
        """Dapatkan provider yang status kesehatannya HEALTHY dan diaktifkan."""
        with self._lock:
            now = __import__("time").time()
            result = []
            for info in self._providers.values():
                if not info.enabled:
                    continue
                # Check cooldown
                if info.cooldown_until and now < info.cooldown_until:
                    continue
                if info.health_status == HealthStatus.HEALTHY:
                    result.append(info)
            return result

    def get_unhealthy_providers(self) -> List[ProviderInfo]:
        """Dapatkan provider yang BUKAN sehat (atasannya untuk debugging)."""
        with self._lock:
            now = __import__("time").time()
            result = []
            for info in self._providers.values():
                if not info.enabled:
                    continue
                if info.cooldown_until and now < info.cooldown_until:
                    continue
                if info.health_status != HealthStatus.HEALTHY:
                    result.append(info)
            return result

    def __repr__(self) -> str:
        with self._lock:
            names = [f"{pid}:{info.provider_name}(p={info.priority},h={info.health_status.value})"
                     for pid, info in self._providers.items()]
            return f"ProviderRegistry({', '.join(names)})"


# Global instance for project-wide use
_default_registry: Optional[ProviderRegistry] = None


def get_default_registry() -> ProviderRegistry:
    """Mendapatkan instance registry default proyek.

    Singleton pattern — digunakan oleh komponen lain tanpa perlu inject manually.
    """
    global _default_registry
    if _default_registry is None:
        _default_registry = ProviderRegistry()
    return _default_registry


def init_default_registry() -> ProviderRegistry:
    """Inisialisasi registry default dengan provider dasar dari konfigurasi.

    Harus dipelopori saat startup aplikasi. Tidak melakukan koneksi jaringan;
    hanya mendaftarkan provider yang sudah dikonfigurasi di Settings.
    """
    from runtime.config import load_settings

    registry = get_default_registry()
    settings = load_settings()

    # Daftarkan provider berdasarkan setting awal
    if settings.provider == "freellmapi":
        registry.register_provider(
            provider_id="freellmapi",
            provider_name="FreeLLMAPI",
            enabled=True,
            priority=1,
            model_id=None,
            capabilities={"chat", "completion"},
            endpoint=settings.base_url,
        )
    else:
        # Default: llama_cpp
        registry.register_provider(
            provider_id="llama_cpp",
            provider_name="LocalLLMProvider",
            enabled=True,
            priority=1,
            model_id=None,
            capabilities={"chat", "completion"},
            endpoint=settings.local_base_url,
        )

    return registry