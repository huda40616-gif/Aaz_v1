"""Quota Tracker — Melacak penggunaan kuota provider AI.

Modul ini menyediakan mekanisme tercentral untuk mencatat penggunaan kuota
per provider, termasuk batas known, penggunaan saat ini, dan status apakah
kuota tersedia atau telah habis. Tidak mengarang informasi kuota — hanya
catat yang diketahui dari respons provider atau konfigurasi.

Bersifat thread-safe menggunakan threading.Lock().
"""

import threading
from enum import Enum
from typing import Any, Dict, Optional, Tuple
import time


class QuotaStatus(Enum):
    """Status kuota provider AI."""

    QUOTA_AVAILABLE = "quota_available"
    QUOTA_EXHAUSTED = "quota_exhausted"
    QUOTA_UNKNOWN = "quota_unknown"


class QuotaTracker:
    """Melacak penggunaan kuota provider AI.

    Mencatat kuota yang diketahui (batas + usage), status saat ini, dan sumber
    informasi kuota. Setiap pembaruan harus didasarkan pada data yang nyata
    dari provider — modul ini TIDAK mengarang atau mengestimasi kuota yang
    tidak diketahui.

    Bersifat thread-safe menggunakan threading.Lock().
    """

    def __init__(self) -> None:
        """Inisialisasi QuotaTracker."""
        self._lock = threading.Lock()
        # provider_id -> {"status": QuotaStatus, "limit": Optional[int], "usage": int, "last_updated": float}
        self._tracker: Dict[str, Dict[str, Any]] = {}

    # ---- Core Operations ----

    def record_request(
        self,
        provider_id: str,
        *,
        estimated_tokens: Optional[int] = None,
        timestamp: Optional[float] = None,
    ) -> None:
        """Catat satu permintaan ke kuota tracker.

        Args:
            provider_id: ID provider yang menerima permintaan
            estimated_tokens: Estimasi token jika tersedia dari respons provider;
                              None jika tidak diketahui
            timestamp: Timestamp epoch opsional; sekarang digunakan jika tidak ada
        """
        now = timestamp or time.time()
        with self._lock:
            if provider_id not in self._tracker:
                self._tracker[provider_id] = {
                    "status": QuotaStatus.QUOTA_UNKNOWN,
                    "limit": None,
                    "usage": 0,
                    "last_updated": now,
                    "estimated_tokens_total": 0,
                }
            info = self._tracker[provider_id]
            info["usage"] = info.get("usage", 0) + 1
            if estimated_tokens is not None:
                info["estimated_tokens_total"] = info.get("estimated_tokens_total", 0) + estimated_tokens
            info["last_updated"] = now
            # Update status berdasarkan pola usage
            self._update_status_from_usage(provider_id, info)

    def _update_status_from_usage(self, provider_id: str, info: Dict[str, Any]) -> None:
        """Update status kuota berdasarkan pola usage.

        Logika sederhana:
        - Jika ada limit yang diketahui dan usage >= limit -> QUOTA_EXHAUSTED
        - Jika tidak ada limit -> QUOTA_AVAILABLE (dengan catatan usage bertambah)
        - Default tetap QUOTA_UNKNOWN jika tidak memiliki data enough
        """
        with self._lock:
            info = self._tracker.get(provider_id)
            if info is None:
                return
            limit = info.get("limit")
            usage = info.get("usage", 0)
            if limit is not None and usage >= limit:
                info["status"] = QuotaStatus.QUOTA_EXHAUSTED
            elif limit is None:
                # Tidak ada limit known; tetap available tapi catat usage
                info["status"] = QuotaStatus.QUOTA_AVAILABLE
            # Jika sudah exhausted, tetap exhausted

    def set_quota_limit(
        self,
        provider_id: str,
        limit: int,
        *,
        timestamp: Optional[float] = None,
    ) -> None:
        """Diketahui batas kuota untuk provider.

        Args:
            provider_id: ID provider
            limit: Batas kuota known (integer >= 0)
            timestamp: Timestamp opsional
        """
        now = timestamp or time.time()
        with self._lock:
            if provider_id not in self._tracker:
                self._tracker[provider_id] = {
                    "status": QuotaStatus.QUOTA_AVAILABLE,
                    "limit": None,
                    "usage": 0,
                    "last_updated": now,
                    "estimated_tokens_total": 0,
                }
            self._tracker[provider_id]["limit"] = limit
            self._tracker[provider_id]["last_updated"] = now
            # Pastikan status sesuai
            info = self._tracker[provider_id]
            if info["usage"] >= limit:
                info["status"] = QuotaStatus.QUOTA_EXHAUSTED
            else:
                info["status"] = QuotaStatus.QUOTA_AVAILABLE

    def reset_usage(self, provider_id: str, *, confirm: bool = False) -> bool:
        """Reset penggunaan kuota untuk provider.

        Hanya berjalan jika confirm=True (mencegah reset tidak sengaja).

        Returns:
            bool: True jika berhasil direset, False jika provider tidak ditemukan
                   atau confirm=False.
        """
        if not confirm:
            return False
        with self._lock:
            if provider_id in self._tracker:
                self._tracker[provider_id]["usage"] = 0
                self._tracker[provider_id]["estimated_tokens_total"] = 0
                self._tracker[provider_id]["status"] = QuotaStatus.QUOTA_AVAILABLE
                self._tracker[provider_id]["last_updated"] = time.time()
                return True
            return False

    # ---- Query Operations ----

    def get_status(self, provider_id: str) -> Tuple[QuotaStatus, Optional[int], int]:
        """Dapatkan status kuota, limit known, dan usage saat ini.

        Returns:
            (QuotaStatus, Optional[int], int) - (status, limit, usage)
            Jika provider tidak terdaftar: (QUOTA_UNKNOWN, None, 0)
        """
        with self._lock:
            info = self._tracker.get(provider_id)
            if info is None:
                return QuotaStatus.QUOTA_UNKNOWN, None, 0
            return (
                info.get("status", QuotaStatus.QUOTA_UNKNOWN),
                info.get("limit"),
                info.get("usage", 0),
            )

    def get_usage(self, provider_id: str) -> Tuple[int, Optional[int]]:
        """Dapatkan usage saat ini dan estimated tokens total.

        Returns:
            (int, Optional[int]) - (usage_count, estimated_tokens_total)
        """
        with self._lock:
            info = self._tracker.get(provider_id)
            if info is None:
                return 0, None
            return info.get("usage", 0), info.get("estimated_tokens_total")

    def get_all_statuses(self) -> Dict[str, Tuple[QuotaStatus, Optional[int], int]]:
        """Dapatkan semua status kuota.

        Returns:
            Dict mapping provider_id -> (status, limit, usage)
        """
        with self._lock:
            result: Dict[str, Tuple[QuotaStatus, Optional[int], int]] = {}
            for pid, info in self._tracker.items():
                result[pid] = (
                    info.get("status", QuotaStatus.QUOTA_UNKNOWN),
                    info.get("limit"),
                    info.get("usage", 0),
                )
            return result

    def is_quota_available(self, provider_id: str) -> bool:
        """Cek apakah kuota tersedia untuk provider ini."""
        status, _, _ = self.get_status(provider_id)
        return status == QuotaStatus.QUOTA_AVAILABLE

    def is_quota_exhausted(self, provider_id: str) -> bool:
        """Cek apakah kuota telah habis untuk provider ini."""
        status, _, _ = self.get_status(provider_id)
        return status == QuotaStatus.QUOTA_EXHAUSTED

    def is_quota_unknown(self, provider_id: str) -> bool:
        """Cek apakah info kuota tidak dikenal untuk provider ini."""
        status, _, _ = self.get_status(provider_id)
        return status == QuotaStatus.QUOTA_UNKNOWN

    # ---- Convenience Markers ----

    def set_quota_available(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Katakan kuota tersedia (tanpa limit known tertentu)."""
        with self._lock:
            if provider_id not in self._tracker:
                self._tracker[provider_id] = {
                    "status": QuotaStatus.QUOTA_AVAILABLE,
                    "limit": None,
                    "usage": 0,
                    "last_updated": (timestamp or time.time()),
                    "estimated_tokens_total": 0,
                }
            else:
                self._tracker[provider_id]["status"] = QuotaStatus.QUOTA_AVAILABLE
                self._tracker[provider_id]["last_updated"] = timestamp or time.time()

    def set_quota_exhausted(self, provider_id: str, *, usage: int = 0, timestamp: Optional[float] = None) -> None:
        """Katakan kuota telah habis dengan usage tertentu."""
        now = timestamp or time.time()
        with self._lock:
            if provider_id not in self._tracker:
                self._tracker[provider_id] = {
                    "status": QuotaStatus.QUOTA_EXHAUSTED,
                    "limit": None,
                    "usage": usage,
                    "last_updated": now,
                    "estimated_tokens_total": 0,
                }
            else:
                self._tracker[provider_id]["status"] = QuotaStatus.QUOTA_EXHAUSTED
                self._tracker[provider_id]["usage"] = usage
                self._tracker[provider_id]["last_updated"] = now

    def set_quota_unknown(self, provider_id: str, *, timestamp: Optional[float] = None) -> None:
        """Katakan info kuota tidak dikenal."""
        now = timestamp or time.time()
        with self._lock:
            if provider_id not in self._tracker:
                self._tracker[provider_id] = {
                    "status": QuotaStatus.QUOTA_UNKNOWN,
                    "limit": None,
                    "usage": 0,
                    "last_updated": now,
                    "estimated_tokens_total": 0,
                }
            else:
                self._tracker[provider_id]["status"] = QuotaStatus.QUOTA_UNKNOWN
                self._tracker[provider_id]["last_updated"] = now

    # ---- Persistence (Optional) ----

    def save_state(self, path: str) -> None:
        """Simpan state kuota ke file JSON.

        Fitur opsional; bukan bagian dari kesesuaian PHASE 2 wajib.
        """
        import json
        try:
            with self._lock:
                data = {}
                for pid, info in self._tracker.items():
                    data[pid] = {
                        "status": info["status"].value,
                        "limit": info.get("limit"),
                        "usage": info.get("usage", 0),
                        "estimated_tokens_total": info.get("estimated_tokens_total", 0),
                        "last_updated": info.get("last_updated", time.time()),
                    }
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass  # Gagal simpan; bukan error kritis

    def load_state(self, path: str) -> None:
        """Muat state kuota dari file JSON setelah restart.

        Fitur opsional; bukan bagian dari kesesuaian PHASE 2 wajib.
        """
        import json
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            with self._lock:
                for pid, val in data.items():
                    try:
                        from enum import Enum
                        status = QuotaStatus(val["status"])
                        self._tracker[pid] = {
                            "status": status,
                            "limit": val.get("limit"),
                            "usage": val.get("usage", 0),
                            "last_updated": val.get("last_updated", time.time()),
                            "estimated_tokens_total": val.get("estimated_tokens_total", 0),
                        }
                    except (ValueError, KeyError, ImportError):
                        continue
        except (OSError, json.JSONDecodeError):
            pass  # Gagal muat; tidak merusak state aktif


# Global instance untuk kemudahan penggunaan
_default_quota_tracker: Optional[QuotaTracker] = None


def get_default_quota_tracker() -> QuotaTracker:
    """Mendapatkan instance QuotaTracker default."""
    global _default_quota_tracker
    if _default_quota_tracker is None:
        _default_quota_tracker = QuotaTracker()
    return _default_quota_tracker


def init_default_quota_tracker() -> QuotaTracker:
    """Inisialisasi quota tracker default."""
    global _default_quota_tracker
    _default_quota_tracker = QuotaTracker()
    return _default_quota_tracker