"""Circuit Breaker — Mekanisme proteksi provider dengan tiga status: CLOSED, OPEN, HALF-OPEN.

Modul ini menyediakan logika circuit breaker yang terintegrasi dengan error classification Phase 3A,
melacak kegagalan provider, menentukan ketika provider "dibuka" atau "ditutup", serta mengelola
durasi cooldown dengan eksponensial growth dan jitter untuk pengujian yang deterministik.

Bertaraf-safe menggunakan threading.RLock() (reentrant; record_failure memanggil helper yang juga mengambil lock).
"""

from __future__ import annotations

import threading
import time
from enum import Enum
from typing import Any, Dict, Optional, Tuple

from security.error_classification import (
    ErrorClassification,
    Retryability,
    classify_error,
)


class BreakerState(Enum):
    """Status drei circuit breaker."""

    CLOSED = "closed"  # Provider available, requests proceed
    OPEN = "open"  # Provider unavailable, requests rejected
    HALF_OPEN = "half_open"  # Controlled probe requests proceed


class CircuitBreaker:
    """
    Circuit Breaker — Melindungi sistem dari provider yang gagal terus-menerus.

    States:
        CLOSED: Provider available, requests may proceed.
                Failures counted per policy; successes reset counter.

        OPEN: Provider unavailable, new requests rejected.
              Cooldown deadline is recorded.
              Requests must not repeatedly hit the failing provider.

        HALF-OPEN: After cooldown deadline.
                   Only a controlled number of probe requests may proceed.
                   Successful probe closes circuit.
                   Failed probe reopens circuit.
    """

    # Batas maksimal probe di HALF-OPEN
    MAX_HALF_OPEN_PROBES = 3

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        cooldown_base_ms: int = 1000,
        cooldown_max_ms: int = 60000,
        jitter_percent: int = 25,
        clock: Optional[Callable[[], float]] = None,
        rng: Optional[Any] = None,
    ) -> None:
        """Inisialisasi Circuit Breaker.

        Args:
            name: Identifier nama breaker (untuk debugging/log)
            failure_threshold: Jumlah kegagalan yang membuka circuit
            cooldown_base_ms: Durasi cooldown dasar dalam ms
            cooldown_max_ms: Maksimal durasi cooldown dalam ms
            jitter_percent: Persentase jitter (+/-) dari delay
            clock: Callable mengembalikan waktu saat ini (ms) untuk testability
            rng: Random instance untuk jitter deterministik (None = random.Random())
        """
        self.name = name
        self.failure_threshold = failure_threshold
        self.cooldown_base_ms = cooldown_base_ms
        self.cooldown_max_ms = cooldown_max_ms
        self.jitter_percent = jitter_percent
        self._clock = clock or time.time
        self._rng = rng or __import__("random").Random()

        self._state: BreakerState = BreakerState.CLOSED
        self._failure_count = 0
        self._last_failure_time: Optional[float] = None
        self._cooldown_deadline: Optional[float] = None
        self._lock = threading.RLock()

    # --- State Access ---

    @property
    def state(self) -> BreakerState:
        """Status saat ini circuit breaker."""
        with self._lock:
            return self._state

    @property
    def failure_count(self) -> int:
        """Jumlah kegagalan tercatat (hanya dihitung di CLOSED -> transition ke OPEN)."""
        with self._lock:
            return self._failure_count

    @property
    def cooldown_deadline(self) -> Optional[float]:
        """Waktu deadline cooldown (epoch float), atau None jika tidak ada."""
        with self._lock:
            return self._cooldown_deadline

    # --- Core Logic ---

    def record_success(self) -> None:
        """Catat berhasilnya permintaan.

        - Reset counter kegagalan di CLOSED
        - Tutup circuit jika sedang HALF-OPEN (probe sukses)
        """
        with self._lock:
            if self._state == BreakerState.CLOSED:
                self._failure_count = 0
            elif self._state == BreakerState.HALF_OPEN:
                # Probe sukses menutup circuit
                self._state = BreakerState.CLOSED
                self._failure_count = 0
                self._cooldown_deadline = None

    def record_failure(self, error_classification: ErrorClassification) -> Tuple[bool, Optional[float]]:
        """Catat kegagalan dan tentukan apakah circuit harus dibuka.

        Args:
            error_classification: Klasifikasi error dari Phase 3A

        Returns:
            Tuple of (should_open: bool, cooldown_deadline_ms: Optional[int])
            - should_open: True jika circuit harus dibuka (melebihi threshold)
            - cooldown_deadline_ms: Delay dalam ms sebelum bisa cek ulang (jika OPEN)
        """
        with self._lock:

            # USER_CANCELLED must not increase provider failure count
            if error_classification == ErrorClassification.USER_CANCELLED:
                return False, 0

            # AMBIGUOUS_EXECUTION must not trigger automatic re-execution behavior
            # at the breaker level; this is handled by the retry controller
            if error_classification == ErrorClassification.AMBIGUOUS_EXECUTION:
                # Sesuai kontrak PHASE3C: status ambigu tidak menambah failure_count,
                # tidak membuka circuit, dan tidak memicu eksekusi ulang otomatis.
                return False, 0

            # INVALID_REQUEST must not be treated as provider outage
            if error_classification == ErrorClassification.INVALID_REQUEST:
                # Do not increment failure count; this is a client error, not provider outage
                return False, 0

            # Authentication failure follows explicit security policy
            # (handled at higher level; here we just track)
            if error_classification == ErrorClassification.AUTHENTICATION_FAILURE:
                # Auth failure does increment failure count and can open circuit
                # following the configured threshold policy
                pass  # fall through to general failure handling below

            # Quota exhaustion respects quota reset information
            # (handled at higher level; we just track the failure)
            pass  # fall through to general failure handling below

            # Transient provider/network failures may contribute to opening circuit
            self._failure_count += 1

            now = self._clock()

            # First failure: record timestamp
            if self._failure_count == 1:
                self._last_failure_time = now

            # Check if we should open the circuit
            should_open = self._failure_count >= self.failure_threshold

            if should_open:
                self._state = BreakerState.OPEN
                self._last_failure_time = now
                # Hitung cooldown deadline
                cooldown_ms = self._calculate_cooldown_ms()
                self._cooldown_deadline = now + (cooldown_ms / 1000.0)

            return should_open, self._get_remaining_cooldown_ms()

    def _calculate_cooldown_ms(self) -> int:
        """Hitung durasi cooldown dengan eksponensial growth dan jitter."""
        # Exponential growth: base_ms * 2^(failure_count - 1)
        # but capped at max_ms
        raw_delay = self.cooldown_base_ms * (2 ** (self._failure_count - 1))
        capped_delay = min(raw_delay, self.cooldown_max_ms)

        # Add jitter: +/- jitter_percent of delayed
        jitter_amount = int(capped_delay * self.jitter_percent / 100 * self._rng.random())
        jittered = capped_delay + jitter_amount if self._rng.random() > 0.5 else capped_delay - jitter_amount

        # Ensure positive and within bounds
        jittered = max(0, min(jittered, self.cooldown_max_ms))
        return jittered

    def _get_remaining_cooldown_ms(self) -> Optional[int]:
        """Sisa waktu cooldown dalam ms (None jika breaker OPEN tapi belum ada deadline)."""
        with self._lock:
            if self._state != BreakerState.OPEN or self._cooldown_deadline is None:
                return None
            remaining = self._cooldown_deadline - self._clock()
            return max(0, int(remaining * 1000))  # konversi dari detik ke ms

    # --- State Transitions ---

    def request_allowed(self) -> bool:
        """Apakah permintaan baru boleh diproses ke provider.

        Returns:
            True jika request bisa proceed, False jika ditolak (di OPEN sebelum deadline)
        """
        with self._lock:
            if self._state == BreakerState.CLOSED:
                return True
            if self._state == BreakerState.OPEN:
                # Cek apakah deadline cooldown sudah lewat
                if self._cooldown_deadline is not None and self._clock() >= self._cooldown_deadline:
                    # Pindah ke HALF-OPEN
                    self._state = BreakerState.HALF_OPEN
                    self._failure_count = 0
                    self._cooldown_deadline = None
                    return True
                return False  # Masih OPEN, tolak request
            if self._state == BreakerState.HALF_OPEN:
                # Di HALF-OPEN, izinkan tapi batasi probe (cek method record_probe_result)
                return True
            return False

    def check_half_open_probe_limit(self, current_probes: int = 0) -> bool:
        """Cek apakah batas probe HALF-OPEN masih tersedia.

        Args:
            current_probes: Jumlah probe sedang berjalan

        Returns:
            True jika probe masih bisa dimulai
        """
        with self._lock:
            if self._state != BreakerState.HALF_OPEN:
                return False
            return current_probes < self.MAX_HALF_OPEN_PROBES

    def record_probe_result(self, success: bool) -> None:
        """Catat hasil probe di HALF-OPEN state.

        Args:
            success: True jika probe sukses, False jika gagal
        """
        with self._lock:
            if self._state != BreakerState.HALF_OPEN:
                return

            if success:
                # Probe sukses menutup circuit
                self._state = BreakerState.CLOSED
                self._failure_count = 0
                self._cooldown_deadline = None
            else:
                # Probe gagal membuka circuit kembali
                self._failure_count += 1
                if self._failure_count >= self.failure_threshold:
                    self._state = BreakerState.OPEN
                    # Hitung cooldown deadline baru
                    cooldown_ms = self._calculate_cooldown_ms()
                    self._cooldown_deadline = self._clock() + (cooldown_ms / 1000.0)

    def reset(self) -> None:
        """Reset breaker ke state CLOSED dengan counter nol."""
        with self._lock:
            self._state = BreakerState.CLOSED
            self._failure_count = 0
            self._last_failure_time = None
            self._cooldown_deadline = None

    def force_open(self) -> None:
        """Paksa circuit ke OPEN state (untuk maintenance/manual intervention)."""
        with self._lock:
            self._state = BreakerState.OPEN
            self._failure_count = self.failure_threshold
            self._last_failure_time = self._clock()
            self._cooldown_deadline = self._clock() + (self._calculate_cooldown_ms() / 1000.0)

    # --- Serialization / State ---
    # Can be persisted as JSON if needed; currently in-memory only.

    def to_dict(self) -> Dict[str, Any]:
        """Serialisasi state breaker ke dict (bisa disimpan/load)."""
        with self._lock:
            return {
                "name": self.name,
                "state": self._state.value,
                "failure_count": self._failure_count,
                "last_failure_time": self._last_failure_time,
                "cooldown_deadline": self._cooldown_deadline,
                "failure_threshold": self.failure_threshold,
                "cooldown_base_ms": self.cooldown_base_ms,
                "cooldown_max_ms": self.cooldown_max_ms,
                "jitter_percent": self.jitter_percent,
            }

    @classmethod
    def from_dict(cls, data: Dict[str, Any], clock=None, rng=None) -> "CircuitBreaker":
        """Membuat CircuitBreaker dari dict (untuk pulih setelah restart)."""
        cb = cls(
            name=data["name"],
            failure_threshold=data["failure_threshold"],
            cooldown_base_ms=data["cooldown_base_ms"],
            cooldown_max_ms=data["cooldown_max_ms"],
            jitter_percent=data["jitter_percent"],
            clock=clock,
            rng=rng,
        )
        cb._state = BreakerState(data["state"])
        cb._failure_count = data["failure_count"]
        cb._last_failure_time = data["last_failure_time"]
        cb._cooldown_deadline = data["cooldown_deadline"]
        return cb


class CooldownManager:
    """Cooldown Manager — Mengelola durasi cooldown per-provider.

    Menggunakan clock injectable untuk deterministik test dan random source
    untuk jitter yang reproducibel. Tidak menggunakan arbitrary sleeps.

    Setiap provider memiliki cooldown deadline mandiri.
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
            default_base_ms: Durasi cooldown default dasar (ms)
            default_max_ms: Durasi cooldown default maksimum (ms)
            jitter_percent: Persentase jitter (+/-)
            clock: Callable waktu saat ini (ms)
            rng: Random instance untuk jitter deterministik
        """
        self.default_base_ms = default_base_ms
        self.default_max_ms = default_max_ms
        self.jitter_percent = jitter_percent
        self._clock = clock or time.time
        self._rng = rng or __import__("random").Random()

        # Provider-specific cooldown tracking
        # provider_id -> cooldown_deadline (epoch float)
        self._cooldown_deadlines: Dict[str, float] = {}
        self._lock = threading.Lock()

    # --- Per-Provider Cooldown ---

    def set_cooldown(self, provider_id: str, base_ms: Optional[int] = None, max_ms: Optional[int] = None) -> None:
        """Setel cooldown untuk provider tertentu.

        Args:
            provider_id: Identifier provider
            base_ms: Durasi dasar (ms); None = gunakan default
            max_ms: Maksimal durasi (ms); None = gunakan default
        """
        with self._lock:
            base = base_ms if base_ms is not None else self.default_base_ms
            maximum = max_ms if max_ms is not None else self.default_max_ms

            # Hitung cooldown dengan jitter
            delay_ms = self._calculate_delay_ms(base)
            deadline = self._clock() + (delay_ms / 1000.0)

            self._cooldown_deadlines[provider_id] = deadline

    def is_in_cooldown(self, provider_id: str, *, check_time: Optional[float] = None) -> bool:
        """Cek apakah provider sedang dalam masa cooldown.

        Args:
            provider_id: Identifier provider
            check_time: Waktu untuk cek (epoch float); None = gunakan clock saat ini

        Returns:
            True jika provider dalam cooldown
        """
        with self._lock:
            deadline = self._cooldown_deadlines.get(provider_id)
            if deadline is None:
                return False

            t = check_time if check_time is not None else self._clock()
            return t < deadline

    def clear_cooldown(self, provider_id: str) -> None:
        """Bersihkan cooldown untuk provider."""
        with self._lock:
            self._cooldown_deadlines.pop(provider_id, None)

    def get_cooldown_deadline(self, provider_id: str) -> Optional[float]:
        """Dapatkan deadline cooldown untuk provider."""
        with self._lock:
            return self._cooldown_deadlines.get(provider_id)

    # --- Jitter Calculation ---

    def _calculate_delay_ms(self, base_ms: int) -> int:
        """Hitung delay dengan jitter deterministik."""
        # Exponential-like growth bisa ditambahkan di sini jika dibutuhkan
        # Untuk saat ini gunakan delay dasar dengan jitter

        # Add jitter: +/- jitter_percent of base
        jitter_amount = int(base_ms * self.jitter_percent / 100 * self._rng.random())
        delayed = base_ms + jitter_amount if self._rng.random() > 0.5 else base_ms - jitter_amount

        # Ensure positive
        delayed = max(0, delayed)
        return delayed

    # --- Serialization / State ---

    def to_dict(self) -> Dict[str, Any]:
        """Serialisasi state cooldown manager ke dict."""
        with self._lock:
            return {
                "default_base_ms": self.default_base_ms,
                "default_max_ms": self.default_max_ms,
                "jitter_percent": self.jitter_percent,
                "cooldown_deadlines": {
                    k: v for k, v in self._cooldown_deadlines.items()
                },
            }

    @classmethod
    def from_dict(cls, data: Dict[str, Any], clock=None) -> "CooldownManager":
        """Membuat CooldownManager dari dict."""
        cm = cls(
            default_base_ms=data["default_base_ms"],
            default_max_ms=data["default_max_ms"],
            jitter_percent=data["jitter_percent"],
        )
        cm._clock = clock or time.time
        cm._cooldown_deadlines = data.get("cooldown_deadlines", {})
        return cm