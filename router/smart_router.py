"""Smart Router — Pemilihan provider AI berdasarkan capability, kesehatan, dan kuota.

Modul ini menyediakan logika routing yang transparent dan dapat diaudit,
menerapkan kebijakan "Free API First" dengan pemfilteran berdasarkan health
dan status kuota provider terdaftar.
"""

from __future__ import annotations

from providers.registry import ProviderInfo, ProviderRegistry
from security.health_monitor import HealthMonitor, HealthStatus
from security.quota_tracker import QuotaTracker, QuotaStatus
from typing import Any, Dict, Optional


class SmartRouter:
    """Router pintar yang memilih provider terbaik untuk tugas yang diberikan.

    Kebijakan routing (dapat dikonfigurasi melalui POLICY):
    1. Free API First — Provider gratis yang sudah dikonfigurasi diprioritaskan
    2. Capability Matching — Provider harus mendukung capability tugas
    3. Health Check — Skip provider yang statusnya tidak sehat
    4. Quota Check — Skip provider kuota habis (jika diketahui)
    5. Local Model Fallback — Telah disetujui untuk PHASE 3 (tidak aktif di PHASE 2)
    6. Transparent Decisions — Setiap keputusan routing dicatat untuk audit
    """

    # Policy konfigurasi routing
    POLICY: Dict[str, Any] = {
        "prioritize_free": True,           # Free API first
        "require_capability_match": True,  # Provider harus support capability tugas
        "minimum_health": HealthStatus.HEALTHY,  # Skip unhealthy providers
        "check_quota": True,               # Check quota availability
        "fallback_to_local": False,        # Not in PHASE 2 (Phase 3)
        "transparent_decisions": True,     # Log every routing decision
    }

    def __init__(
        self,
        registry: ProviderRegistry,
        health_monitor: HealthMonitor,
        quota_tracker: QuotaTracker,
        *,
        policy: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Inisialisasi SmartRouter.

        Args:
            registry: Instance ProviderRegistry untuk metadata provider
            health_monitor: Instance HealthMonitor untuk status kesehatan
            quota_tracker: Instance QuotaTracker untuk status kuota
            policy: Dictionary policy routing (opsional, gunakan POLICY default)
        """
        self._registry = registry
        self._health_monitor = health_monitor
        self._quota_tracker = quota_tracker
        if policy is not None:
            self.POLICY.update(policy)

    # ---- Core Routing ----

    def route(
        self,
        capability: str,
        *,
        require_healthy: bool = True,
        require_quota: bool = True,
    ) -> Optional[ProviderInfo]:
        """Pilih provider terbaik untuk capability yang diberikan.

        Args:
            capability: Capability yang diperlukan (contoh: "chat", "completion")
            require_healthy: Jika True, skip provider yang statusnya bukan HEALTHY
            require_quota: Jika True, skip provider kuota habis jika diketahui

        Returns:
            ProviderInfo terbaik atau None jika tidak ada provider yang memenuhi syarat
        """
        candidates = self._filter_providers(capability, require_healthy, require_quota)

        if not candidates:
            return None

        # Urutkan berdasarkan priority (nilai lebih rendah = lebih tinggi priority)
        # Urutan terbalik: urutkan dari priority ter rendah (tinggi) ke tinggi (rendah)
        # lalu ambil yang pertama (paling tinggi priority)
        ordered = sorted(candidates, key=lambda p: (p.priority, p.provider_id))

        # Ambil provider dengan priority terbaik (nilai priority terendah)
        best = ordered[0]

        if self.POLICY["transparent_decisions"]:
            self._record_decision(capability, best)

        return best

    # ---- Filtering Steps ----

    def _filter_providers(
        self,
        capability: str,
        require_healthy: bool,
        require_quota: bool,
    ) -> list[ProviderInfo]:
        """Filter providers berdasarkan policy yang berlaku."""

        # Ambil semua provider yang terdaftar dan diaktifkan
        all_providers = self._registry.get_enabled_providers_by_priority()

        filtered: list[ProviderInfo] = []

        for provider in all_providers:
            # Step 1: Cek capability match
            if self.POLICY["require_capability_match"]:
                if capability not in provider.capabilities:
                    continue  # Provider tidak support capability ini

            # Step 2: Cek health status
            if require_healthy:
                current_health, _ = self._health_monitor.get_status(
                    provider.provider_id
                )
                if current_health != HealthStatus.HEALTHY:
                    continue  # Provider tidak sehat

            # Step 3: Cek quota status
            if require_quota and self.POLICY["check_quota"]:
                quota_status, _, _ = self._quota_tracker.get_status(
                    provider.provider_id
                )
                if quota_status == QuotaStatus.QUOTA_EXHAUSTED:
                    continue  # Provider kuota habis

            filtered.append(provider)

        return filtered

    # ---- Decision Recording ----

    def _record_decision(
        self,
        capability: str,
        selected: ProviderInfo,
    ) -> None:
        """Catat keputusan routing untuk audit trail.

        Catatan mencakup:
        - Capability yang dicari
        - Provider yang dipilih
        - Alasan filtering (apa yang di-filter dan kenapa)
        - Status kesehatan dan kuota pada saat routing
        """
        import json
        from pathlib import Path
        from datetime import datetime

        decision_log: Dict[str, Any] = {
            "timestamp": datetime.now().isoformat(),
            "capability": capability,
            "selected_provider_id": selected.provider_id,
            "selected_provider_name": selected.provider_name,
            "selected_provider_priority": selected.priority,
            "selected_health_status": selected.health_status.value,
            "selected_quota_status": selected.quota_status.value,
            "all_filtered_out_reasons": [],
        }

        # Kumpulkan alasan filtering untuk provider yang di-filter out
        all_providers = self._registry.get_enabled_providers_by_priority()
        for provider in all_providers:
            reasons: list[str] = []

            # Cek capability
            if self.POLICY["require_capability_match"] and capability not in provider.capabilities:
                reasons.append("capability_not_supported")

            # Cek health
            if provider.health_status != HealthStatus.HEALTHY:
                reasons.append(f"unhealthy_{provider.health_status.value}")

            # Cek quota
            quota_status, _, _ = self._quota_tracker.get_status(provider.provider_id)
            if quota_status == QuotaStatus.QUOTA_EXHAUSTED:
                reasons.append("quota_exhausted")

            if reasons:
                decision_log["all_filtered_out_reasons"].append(
                    {
                        "provider_id": provider.provider_id,
                        "provider_name": provider.provider_name,
                        "reasons": reasons,
                    }
                )

        # Tulis ke file log
        log_path = Path(__file__).resolve().parent / "routing_decisions.jsonl"
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(decision_log, ensure_ascii=False) + "\n")

    # ---- Convenience Methods ----

    def select_fallback(
        self,
        excluded_provider_id: str,
        capability: str,
        *,
        require_healthy: bool = True,
        require_quota: bool = True,
    ) -> Optional[ProviderInfo]:
        """Pilih fallback provider setelah pengecualian.

        Args:
            excluded_provider_id: ID provider yang harus dihindari
            capability: Capability yang diperlukan
            require_healthy: Jika True, hanya pilih yang sehat
            require_quota: Jika True, cek kuota

        Returns:
            ProviderInfo fallback atau None
        """
        candidates = self._filter_providers(capability, require_healthy, require_quota)

        # Remove excluded provider
        candidates = [p for p in candidates if p.provider_id != excluded_provider_id]

        if not candidates:
            return None

        ordered = sorted(candidates, key=lambda p: (p.priority, p.provider_id))
        return ordered[0]

    def get_available_providers(
        self,
        capability: str,
        *,
        require_healthy: bool = True,
        require_quota: bool = True,
    ) -> list[ProviderInfo]:
        """Dapatkan semua provider yang memenuhi syarat (tidak memilih yang terbaik)."""

        return self._filter_providers(capability, require_healthy, require_quota)

    def __repr__(self) -> str:
        return f"SmartRouter(policy={self.POLICY})"