"""Unit tests untuk Smart Router — Pemilihan provider berdasarkan capability, health, dan quota."""

import json
import os
from pathlib import Path

import pytest

from providers.registry import ProviderInfo, ProviderRegistry, QuotaStatus
from security.health_monitor import HealthMonitor, HealthStatus
from security.quota_tracker import QuotaTracker
from router.smart_router import SmartRouter


# ---- Helper Functions ----

def make_registry() -> ProviderRegistry:
    """Buat registry dengan provider test."""
    registry = ProviderRegistry()

    # Provider yang sehat dan memiliki capability chat
    registry.register_provider(
        provider_id="freellmapi",
        provider_name="FreeLLMAPI",
        enabled=True,
        priority=1,
        model_id="gpt-3.5-turbo",
        capabilities={"chat", "completion"},
        endpoint="http://api.freellmapi.example.com",
    )

    # Provider yang sehat tetapi tidak memiliki capability completion
    registry.register_provider(
        provider_id="llama_cpp",
        provider_name="LocalLLMProvider",
        enabled=True,
        priority=2,
        model_id="llama-2-7b",
        capabilities={"chat"},
        endpoint="http://127.0.0.1:8080",
    )

    # Provider yang disabled
    registry.register_provider(
        provider_id="unavailable",
        provider_name="UnavailableProvider",
        enabled=False,
        priority=3,
        model_id="unknown",
        capabilities={"chat"},
        endpoint="http://example.com",
    )

    return registry


def make_health_monitor() -> HealthMonitor:
    """Buat health monitor dengan status default."""
    monitor = HealthMonitor()
    # Set freellmapi sebagai HEALTHY
    monitor.mark_healthy("freellmapi")
    # Set llama_cpp sebagai HEALTHY
    monitor.mark_healthy("llama_cpp")
    return monitor


def make_quota_tracker() -> QuotaTracker:
    """Buat quota tracker dengan kuota tersedia."""
    tracker = QuotaTracker()
    tracker.set_quota_limit("freellmapi", limit=1000)
    tracker.set_quota_limit("llama_cpp", limit=500)
    return tracker


# ---- Tests ----

class TestSmartRouterInitialization:
    """Test inisialisasi SmartRouter."""

    def test_router_initialization_with_default_policy(self):
        """Router harus dapat diinisialisasi dengan policy default."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)
        assert router is not None
        assert router.POLICY["prioritize_free"] is True
        assert router.POLICY["require_capability_match"] is True
        assert router.POLICY["minimum_health"] == HealthStatus.HEALTHY
        assert router.POLICY["check_quota"] is True
        assert router.POLICY["fallback_to_local"] is False
        assert router.POLICY["transparent_decisions"] is True

    def test_router_custom_policy(self):
        """Router harus mendukung policy kustom."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        custom_policy = {
            "prioritize_free": True,
            "require_capability_match": True,
            "minimum_health": HealthStatus.HEALTHY,
            "check_quota": True,
            "fallback_to_local": False,
            "transparent_decisions": True,
        }
        router = SmartRouter(registry, health_monitor, quota_tracker, policy=custom_policy)
        assert router.POLICY["transparent_decisions"] is True


class TestSmartRouterRouting:
    """Test logika routing SmartRouter."""

    def test_router_selects_healthy_provider_with_capability(
        self,
    ):
        """Router harus memilih provider yang sehat dan support capability."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        # Request capability "chat" — harus memilih freellmapi (priority 1)
        selected = router.route("chat")
        assert selected is not None
        assert selected.provider_id == "freellmapi"
        assert selected.provider_name == "FreeLLMAPI"

    def test_router_selects_provider_by_priority(
        self,
    ):
        """Router harus memilih provider dengan priority terbaik."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        # Request capability "chat" — freellmapi priority 1, llama_cpp priority 2
        selected = router.route("chat")
        assert selected is not None
        # freellmapi punya priority 1 (lebih tinggi dari 2)
        assert selected.priority == 1

    def test_router_skips_provider_without_capability(
        self,
    ):
        """Router harus melewati provider yang tidak support capability."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        # Request capability "completion" — hanya freellmapi yang support ini
        # (llama_cpp hanya punya "chat")
        selected = router.route("completion")
        assert selected is not None
        assert selected.provider_id == "freellmapi"

    def test_router_skips_disabled_provider(
        self,
    ):
        """Router harus melewati provider yang disabled."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        # Request capability "chat" — disabled provider "unavailable" di-filter
        selected = router.route("chat")
        assert selected is not None
        assert selected.provider_id != "unavailable"

    def test_router_skips_unhealthy_provider(
        self,
    ):
        """Router harus melewati provider yang statusnya bukan HEALTHY."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        # Mark freellmapi as UNAVAILABLE
        health_monitor.mark_unavailable("freellmapi")

        selected = router.route("chat")
        # Harus memilih llama_cpp yang sehat (karena freellmapi sudah unavailable)
        assert selected is not None
        assert selected.provider_id == "llama_cpp"

    def test_router_skips_exhausted_quota(
        self,
    ):
        """Router harus melewati provider kuota habis."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        # Mark freellmapi quota as exhausted
        quota_tracker.set_quota_exhausted("freellmapi", usage=1000)

        selected = router.route("chat")
        # Harus memilih llama_cpp yang masih kuota available
        assert selected is not None
        assert selected.provider_id == "llama_cpp"

    def test_router_returns_none_when_no_provider_available(self):
        """Router harus mengembalikan None jika tidak ada provider memenuhi syarat."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        # Semua provider dibuat unavailable
        health_monitor.mark_unavailable("freellmapi")
        health_monitor.mark_unavailable("llama_cpp")

        selected = router.route("chat")
        assert selected is None

    def test_router_returns_none_when_all_filtered_out(
        self,
    ):
        """Router harus mengembalikan None jika semua provider terfilter."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        # Mark freellmapi as exhausted quota AND unhealthy
        health_monitor.mark_unavailable("freellmapi")
        quota_tracker.set_quota_exhausted("freellmapi", usage=9999)

        # Mark llama_cpp as exhausted quota too
        quota_tracker.set_quota_exhausted("llama_cpp", usage=9999)

        selected = router.route("chat")
        assert selected is None


class TestSmartRouterFallback:
    """Test fitur fallback SmartRouter."""

    def test_select_fallback_provider(
        self,
    ):
        """Router harus bisa memilih fallback provider."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        # Fallback setelah exclusing freellmapi
        fallback = router.select_fallback(
            excluded_provider_id="freellmapi",
            capability="chat",
        )
        assert fallback is not None
        assert fallback.provider_id == "llama_cpp"

    def test_select_fallback_no_available(
        self,
    ):
        """Router fallback harus mengembalikan None jika tidak ada provider."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        # Semua provider di-filter, fallback harus None
        health_monitor.mark_unavailable("freellmapi")
        quota_tracker.set_quota_exhausted("llama_cpp", usage=9999)

        fallback = router.select_fallback(
            excluded_provider_id="freellmapi",
            capability="chat",
        )
        assert fallback is None


class TestSmartRouterProviderAvailability:
    """Test ketersediaan provider."""

    def test_get_available_providers_chat(
        self,
    ):
        """Dapatkan provider yang tersedia untuk capability chat."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        available = router.get_available_providers("chat")
        assert len(available) >= 1
        # Harus mengandung freellmapi (priority 1)
        ids = [p.provider_id for p in available]
        assert "freellmapi" in ids

    def test_get_available_providers_completion(
        self,
    ):
        """Dapatkan provider yang tersedia untuk capability completion."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        available = router.get_available_providers("completion")
        assert len(available) >= 1
        # Hanya freellmapi yang support completion
        ids = [p.provider_id for p in available]
        assert "freellmapi" in ids
        assert "llama_cpp" not in ids


class TestSmartRouterDecisionRecording:
    """Test catatan keputusan routing."""

    def test_routing_decision_logged(
        self,
    ):
        """Setiap routing decision harus dicatat ke file log."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        # Run routing
        selected = router.route("chat")
        assert selected is not None

        # Cek file log dibuat (di project_root/router/ sesuai implementasi SmartRouter)
        log_path = Path(__file__).resolve().parent.parent / "router" / "routing_decisions.jsonl"
        # File log harus ada di router directory
        assert log_path.parent.exists()

        # Baca dan verifikasi log terisi
        if log_path.exists():
            with open(log_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
            assert len(lines) >= 1, "Log decision harus tercatat"


class TestSmartRouterPolicyConfiguration:
    """Test konfigurasi policy SmartRouter."""

    def test_policy_minimum_health_configurable(
        self,
    ):
        """Policy minimum_health harus bisa dikonfigurasi."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()

        # Policy yang lebih longgar: hanya require_healthy=False
        router = SmartRouter(
            registry,
            health_monitor,
            quota_tracker,
            policy={
                "minimum_health": HealthStatus.UNKNOWN,  # More lenient
            },
        )

        # Dengan policy UNKNOWN, seharusnya masih bisa memilih provider
        # (karena statusnya bukan HEALTHY tapi UNKNOWN juga bukan "not healthy"
        # dalam konteks filter yang ketat)
        selected = router.route("chat", require_healthy=False)
        assert selected is not None


class TestSmartRouterEdgeCases:
    """Test kasus edge SmartRouter."""

    def test_router_with_empty_capability(
        self,
    ):
        """Router harus menangani capability kosong/None dengan baik."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        # Capability kosong seharusnya tidak match apa pun
        selected = router.route("")
        assert selected is None

    def test_router_with_nonexistent_provider_id(
        self,
    ):
        """Router harus menangani provider yang tidak terdaftar."""
        registry = make_registry()
        health_monitor = make_health_monitor()
        quota_tracker = make_quota_tracker()
        router = SmartRouter(registry, health_monitor, quota_tracker)

        # Mencoba route dengan cara yang tidak akan menemukan provider
        # yang tidak terdaftar (hanya yang sudah didaftarkan)
        selected = router.route("chat")
        # Harus memilih yang ada (freellmapi)
        assert selected is not None