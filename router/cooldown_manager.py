"""Cooldown Manager — Mengelola durasi cooldown per-provider.

Modul ini bekerja berdampingan dengan Circuit Breaker untuk menyediakan
durasi cooldown yang terkontrol setelah kegagalan provider. Mendukung:
- Durasi base dan maksimum yang bisa dikonfigurasi
- Jitter deterministik dengan RNG injectable
- Clock injectable untuk testabilitas
- Tracking per-provider yang terisolasi
- Clear dan reset cooldown

Tidak menggunakan arbitrary sleeps di dalam unit test.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, Optional, Tuple

from security.error_classification import ErrorClassification


class CooldownManager:
    """Cooldown Manager — Mengelola durasi cooldown per-provider.

    Setiap provider memiliki cooldown deadline mandiri yang dihitung berdasarkan:
    - Durasi base yang dikonfigurasi
    - Durasi maksimum yang dibatasi
    - Jitter deterministik dengan RNG injectable
    - Clock injectable untuk testabilitas absolut

    Tidak menggunakan arbitrary sleeps di dalam unit test.
    State terisolasi per-provider.
    """

    def __init__(
        self,
        default_base_ms: int = 1000,
        default_max_ms: int = 60000,
        jitter_percent: int = 25,
        clock: Optional[Callable[[], float]] = None,
        rng: Optional[Any] = None,
    ) -> None:
        """Inisialisasi Cooldown Manager.

        Args:
            default_base_ms: Durasi cooldown dasar default (ms)
            default_max_ms: Maksimal durasi cooldown default (ms)
            jitter_percent: Persentase jitter (+/-) dari durasi base
            clock: Callable mengembalikan waktu epoch float (ms) untuk testability
            rng: Random instance untuk jitter deterministik (None = random.Random())
        """
        self.default_base_ms = default_base_ms
        self.default_max_ms = default_max_ms
        self.jitter_percent = jitter_percent
        self._clock = clock or time.time
        self._rng = rng or __import__("random").Random()

        # Provider-specific cooldown tracking
        # provider_id -> epoch float deadline kapan cooldown berakhir
        self._provider_deadlines: Dict[str, float] = {}
        self._lock = threading.Lock()

    # --- Core Operations ---

    def start_cooldown(
        self,
        provider_id: str,
        *,
        base_ms: Optional[int] = None,
        max_ms: Optional[int] = None,
    ) -> None:
        """Mulai masa cooldown untuk provider.

        Args:
            provider_id: Identifier provider
            base_ms: Durasi dasar opsional (ms); None = gunakan default
            max_ms: Maksimal durasi opsional (ms); None = gunakan default
        """
        with self._lock:
            base = base_ms if base_ms is not None else self.default_base_ms
            maximum = max_ms if max_ms is not None else self.default_max_ms

            # Pastikan base tidak melebihi max
            base = min(base, maximum)

            # Hitung delay dengan jitter deterministik
            delay_ms = self._calculate_delay_ms(base)

            # Deadline = sekarang + delay (dalam detik)
            deadline = self._clock() + (delay_ms / 1000.0)

            self._provider_deadlines[provider_id] = deadline

    def is_in_cooldown(self, provider_id: str, *, check_time: Optional[float] = None) -> bool:
        """Cek apakah provider sedang dalam masa cooldown.

        Args:
            provider_id: Identifier provider
            check_time: Waktu untuk cek (epoch float); None = gunakan clock saat ini

        Returns:
            True jika provider dalam masa cooldown, False jika sudah lewat atau tidak ada cooldown
        """
        with self._lock:
            deadline = self._provider_deadlines.get(provider_id)
            if deadline is None:
                return False  # Tidak ada cooldown yang aktif

            t = check_time if check_time is not None else self._clock()
            return t < deadline

    def clear_cooldown(self, provider_id: str) -> None:
        """Bersihkan cooldown untuk provider tertentu."""
        with self._lock:
            self._provider_deadlines.pop(provider_id, None)

    def get_cooldown_info(self, provider_id: str) -> Optional[Dict[str, Any]]:
        """Dapatkan info cooldown provider.

        Returns:
            Dict dengan keys: 'deadline', 'remaining_ms', 'in_cooldown'
            atau None jika provider tidak ada di tracking.
        """
        with self._lock:
            deadline = self._provider_deadlines.get(provider_id)
            if deadline is None:
                return None

            now = self._clock()
            remaining_ms = max(0, int((deadline - now) * 1000))

            return {
                "provider_id": provider_id,
                "deadline": deadline,
                "remaining_ms": remaining_ms,
                "in_cooldown": now < deadline,
            }

    # --- Jitter Calculation ---

    def _calculate_delay_ms(self, base_ms: int) -> int:
        """Hitung delay dengan jitter deterministik.

        Jitter dihasilkan dari random.Random() dengan seed yang bisa di-inject.
        Jitter +/- jitter_percent dari base_ms.

        Returns:
            Delay dalam ms setelah jitter diterapkan.
        """
        # Hitam jitter amount: +/- jitter_percent% dari base_ms
        jitter_amount = int(base_ms * self.jitter_percent / 100 * self._rng.random())

        # Arah jitter: 50% chance positive, 50% negative
        if self._rng.random() > 0.5:
            delayed = base_ms + jitter_amount
        else:
            delayed = base_ms - jitter_amount

        # Pastikan positif dan tidak nol jika base_ms > 0
        delayed = max(1, delayed) if base_ms > 0 else 0
        return delayed

    # --- Persistence (Optional) ---

    def save_state(self, path: str) -> None:
        """Simpan state cooldown ke file (opsional, fitur fase 3 lanjut).

        Fitur ini opsional dan tidak digunakan secara default di Phase 3C.
        Jika digunakan, file hanya berisi mapping provider_id -> deadline epoch.
        """
        import json
        try:
            with self._lock:
                data = self.to_dict()
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass  # Gagal simpan; bukan error kritis

    def load_state(self, path: str) -> None:
        """Muat state cooldown dari file (opsional, fitur fase 3 lanjut).

        Fitur ini opsional. Jika file tidak ditemukan atau rusak, state in-memory
        tetap digunakan dan cooldown baru bisa dimulai.
        """
        import json
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            with self._lock:
                self._provider_deadlines = data.get("cooldown_deadlines", {})
        except (OSError, json.JSONDecodeError):
            pass  # Gagal muat; tidak merusak state in-memory aktif

    # --- Serialization ---

    def to_dict(self) -> Dict[str, Any]:
        """Serialisasi state ke dict."""
        with self._lock:
            return {
                "default_base_ms": self.default_base_ms,
                "default_max_ms": self.default_max_ms,
                "jitter_percent": self.jitter_percent,
                "provider_deadlines": dict(self._provider_deadlines),
            }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CooldownManager":
        """Membuat CooldownManager dari dict."""
        cm = cls(
            default_base_ms=data.get("default_base_ms", 1000),
            default_max_ms=data.get("default_max_ms", 60000),
            jitter_percent=data.get("jitter_percent", 25),
        )
        cm._provider_deadlines = data.get("cooldown_deadlines", {})
        return cm