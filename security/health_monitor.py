"""Health Monitor — Melacak status kesehatan provider AI.

Modul ini menyediakan enum status kesehatan dan mekanisme tercentral untuk
mencatat status setiap provider. Komponen ini TIDAK melakukan koneksi jaringan
atau pemeriksaan kesehatan aktif — hanya mencatat status yang diberikan oleh
pemicu eksternal (misalnya dari penanganan error provider).

Bersifat thread-safe menggunakan threading.Lock().
"""

import threading
from enum import Enum
from typing import Any, Dict, Optional, Tuple
import time


class HealthStatus(Enum):
    """Status kesehatan provider AI yang dapat dipantau."""

    HEALTHY = "healthy"
    RATE_LIMITED = "rate_limited"
    QUOTA_EXHAUSTED = "quota_exhausted"
    AUTH_FAILED = "auth_failed"
    UNAVAILABLE = "unavailable"
    TIMEOUT = "timeout"
    DISABLED = "disabled"
    UNKNOWN = "unknown"


class HealthMonitor:
    """Melacak status kesehatan provider AI.

    Menggunakan registry internal untuk menyimpan status per-provider beserta
    timestamp terakhir pemeriksaan. Semua operasi thread-safe.

    TIDAK melakukan koneksi jaringan atau pemeriksaan aktif. Semua status
    harus dialokasikan oleh pemicu eksternal (misalnya penanganan error dari
    FreeLLMAPI atau LocalLLMProvider).
    """

    def __init__(self, registry: Optional[Any] = None) -> None:
        """Inisialisasi HealthMonitor.

        Args:
            registry: Instance ProviderRegistry opsional. Jika None, membuat internal
                      dict yang sederhana untuk tracking.
        """
        self._lock = threading.Lock()
        self._status: Dict[str, Tuple[HealthStatus, float]] = {}  # provider_id -> (status, epoch)
        self._registry = registry  # Reference optional

    # ---- Core Operations ----

    def update_status(
        self,
        provider_id: str,
        status: HealthStatus,
        *,
        timestamp: Optional[float] = None,
    ) -> None:
        """Update status kesehatan provider.

        Args:
            provider_id: ID provider yang diawasi
            status: Status kesehatan baru
            timestamp: Timestamp epoch opsional; sekarang digunakan jika tidak ada
        """
        now = timestamp or time.time()
        with self._lock:
            self._status[provider_id] = (status, now)

    # ---- Query Operations ----

    def get_status(self, provider_id: str) -> Tuple[HealthStatus, float]:
        """Dapatkan status kesehatan dan timestamp untuk provider.

        Returns:
            (HealthStatus, float) - (status, timestamp_epoch). Jika provider never
            dicek, returns (HealthStatus.UNKNOWN, 0.0).
        """
        with self._lock:
            if provider_id in self._status:
                return self._status[provider_id]
            return HealthStatus.UNKNOWN, 0.0

    def get_all_statuses(self) -> Dict[str, Tuple[HealthStatus, float]]:
        """Dapatkan semua status yang tercatat.

        Returns:
            Dict[str, Tuple[HealthStatus, float]] - Copy mapping provider_id -> (status, timestamp)
        """
        with self._lock:
            return dict(self._status)

    def is_healthy(self, provider_id: str, *, check_time: Optional[float] = None) -> bool:
        """Cek apakah provider sedang dalam status SEHAT."""
        status, _ = self.get_status(provider_id)
        return status == HealthStatus.HEALTHY

    def is_unhealthy(self, provider_id: str) -> bool:
        """Cek apakah provider status BUKAN sehat."""
        status, _ = self.get_status(provider_id)
        return status != HealthStatus.HEALTHY

    def is_unknown(self, provider_id: str) -> bool:
        """Cek apakah status provider UNKNOWN."""
        status, _ = self.get_status(provider_id)
        return status == HealthStatus.UNKNOWN

    # ---- Convenience Markers ----

    def mark_healthy(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai SEHAT."""
        self.update_status(provider_id, HealthStatus.HEALTHY, timestamp=timestamp)

    def mark_rate_limited(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai RATE_LIMITED."""
        self.update_status(provider_id, HealthStatus.RATE_LIMITED, timestamp=timestamp)

    def mark_quota_exhausted(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai QUOTA_EXHAUSTED."""
        self.update_status(provider_id, HealthStatus.QUOTA_EXHAUSTED, timestamp=timestamp)

    def mark_auth_failed(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai AUTH_FAILED."""
        self.update_status(provider_id, HealthStatus.AUTH_FAILED, timestamp=timestamp)

    def mark_unavailable(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai UNAVAILABLE."""
        self.update_status(provider_id, HealthStatus.UNAVAILABLE, timestamp=timestamp)

    def mark_timeout(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai TIMEOUT."""
        self.update_status(provider_id, HealthStatus.TIMEOUT, timestamp=timestamp)

    def mark_disabled(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai DISABLED."""
        self.update_status(provider_id, HealthStatus.DISABLED, timestamp=timestamp)

    def mark_unknown(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Label provider sebagai UNKNOWN."""
        self.update_status(provider_id, HealthStatus.UNKNOWN, timestamp=timestamp)

    # ---- Persistence (Optional) ----

    def save_state(self, path: str) -> None:
        """Simpan status ke file JSON untuk pulih setelah restart.

        Fitur opsional; bukan bagian dari kesesuaian PHASE 2 wajib.
        """
        import json
        try:
            with self._lock:
                data = {
                    pid: {"status": s.value, "timestamp": t}
                    for pid, (s, t) in self._status.items()
                }
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass  # Gagal simpan; bukan error kritis

    def load_state(self, path: str) -> None:
        """Muat status dari file JSON setelah restart.

        Fitur opsional; bukan bagian dari kesesuaian PHASE 2 wajib.
        """
        import json
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            with self._lock:
                for pid, val in data.items():
                    try:
                        status = HealthStatus(val["status"])
                        self._status[pid] = (status, val.get("timestamp", time.time()))
                    except (ValueError, KeyError):
                        continue
        except (OSError, json.JSONDecodeError):
            pass  # Gagal muat; tidak merusak status aktif


# Global instance untuk kemudahan penggunaan
_default_health_monitor: Optional[HealthMonitor] = None


def get_default_health_monitor() -> HealthMonitor:
    """Mendapatkan instance HealthMonitor default."""
    global _default_health_monitor
    if _default_health_monitor is None:
        _default_health_monitor = HealthMonitor()
    return _default_health_monitor


def init_default_health_monitor() -> HealthMonitor:
    """Inisialisasi health monitor default."""
    global _default_health_monitor
    _default_health_monitor = HealthMonitor()
    return _default_health_monitor