"""Tests terisolasi untuk ProviderRegistry.

Cakupan:
- Inisialisasi registry
- Create: register_provider
- Read: get_provider, provider_exists, list_providers
- Update: set_provider_health, mark_*, set_provider_enabled, set_provider_quota
- Delete: penanganan provider yang tidak ditemukan (registry tidak punya delete eksplisit)
- Penanganan ID duplikat: register_provider menimpa entri yang ada (overwrite)
- Konsistensi HealthStatus: enum kanonis dari security.health_monitor
- Edge cases: timestamp, usage negatif, provider unknown

Semua tes menggunakan data sintetis, tidak memanggil API eksternal,
dan tidak bergantung pada provider produksi.
"""

import pytest

from providers.registry import ProviderInfo, ProviderRegistry, QuotaStatus
from security.health_monitor import HealthStatus


class TestProviderRegistryInitialization:
    """Test inisialisasi registry."""

    def test_registry_starts_empty(self):
        """Registry baru tidak memiliki provider."""
        registry = ProviderRegistry()
        assert registry.list_providers() == []

    def test_provider_exists_returns_false_for_empty_registry(self):
        """provider_exists mengembalikan False untuk registry kosong."""
        registry = ProviderRegistry()
        assert registry.provider_exists("anything") is False

    def test_get_provider_returns_none_for_empty_registry(self):
        """get_provider mengembalikan None untuk registry kosong."""
        registry = ProviderRegistry()
        assert registry.get_provider("anything") is None


class TestProviderRegistryCreate:
    """Test create (register_provider)."""

    def test_register_provider_success(self):
        """Provider dapat didaftarkan."""
        registry = ProviderRegistry()
        registry.register_provider(
            provider_id="test_provider",
            provider_name="Test Provider",
            enabled=True,
            priority=1,
            model_id="test-model",
            capabilities={"chat", "completion"},
        )
        assert registry.provider_exists("test_provider") is True

    def test_register_provider_defaults(self):
        """Provider didaftarkan dengan nilai default yang benar."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")
        info = registry.get_provider("p1")
        assert info is not None
        assert info.enabled is True
        assert info.priority == 0
        assert info.model_id is None
        assert info.capabilities == set()
        assert info.endpoint is None
        assert info.health_status == HealthStatus.UNKNOWN
        assert info.quota_status == QuotaStatus.QUOTA_UNKNOWN

    def test_register_provider_with_all_options(self):
        """Provider didaftarkan dengan semua opsi."""
        registry = ProviderRegistry()
        registry.register_provider(
            provider_id="full",
            provider_name="Full Provider",
            enabled=False,
            priority=5,
            model_id="model-x",
            capabilities={"chat"},
            endpoint="http://127.0.0.1:9999",
        )
        info = registry.get_provider("full")
        assert info is not None
        assert info.enabled is False
        assert info.priority == 5
        assert info.model_id == "model-x"
        assert info.capabilities == {"chat"}
        assert info.endpoint == "http://127.0.0.1:9999"

    def test_register_duplicate_id_overwrites(self):
        """Mendaftarkan ID yang sama akan menimpa entri sebelumnya."""
        registry = ProviderRegistry()
        registry.register_provider(
            provider_id="dup",
            provider_name="First",
            priority=1,
        )
        registry.register_provider(
            provider_id="dup",
            provider_name="Second",
            priority=2,
        )
        assert len(registry.list_providers()) == 1
        info = registry.get_provider("dup")
        assert info is not None
        assert info.provider_name == "Second"
        assert info.priority == 2


class TestProviderRegistryRead:
    """Test read (get_provider, provider_exists, list_providers)."""

    def test_get_provider_returns_correct_info(self):
        """get_provider mengembalikan ProviderInfo yang benar."""
        registry = ProviderRegistry()
        registry.register_provider(
            provider_id="read_test",
            provider_name="Read Test",
            enabled=True,
            priority=3,
            model_id="read-model",
            capabilities={"chat", "completion"},
            endpoint="http://example.com",
        )
        info = registry.get_provider("read_test")
        assert info is not None
        assert info.provider_id == "read_test"
        assert info.provider_name == "Read Test"
        assert info.enabled is True
        assert info.priority == 3
        assert info.model_id == "read-model"
        assert info.capabilities == {"chat", "completion"}
        assert info.endpoint == "http://example.com"

    def test_get_provider_returns_none_for_unknown(self):
        """get_provider mengembalikan None untuk provider yang tidak ada."""
        registry = ProviderRegistry()
        assert registry.get_provider("nonexistent") is None

    def test_list_providers_returns_all(self):
        """list_providers mengembalikan semua provider terdaftar."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")
        registry.register_provider(provider_id="p2", provider_name="P2")
        registry.register_provider(provider_id="p3", provider_name="P3")
        providers = registry.list_providers()
        assert len(providers) == 3
        ids = {p.provider_id for p in providers}
        assert ids == {"p1", "p2", "p3"}

    def test_provider_exists_returns_true_for_registered(self):
        """provider_exists mengembalikan True untuk provider yang terdaftar."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="exists_test", provider_name="Test")
        assert registry.provider_exists("exists_test") is True

    def test_provider_exists_returns_false_for_unknown(self):
        """provider_exists mengembalikan False untuk provider yang tidak ada."""
        registry = ProviderRegistry()
        assert registry.provider_exists("ghost") is False


class TestProviderRegistryUpdate:
    """Test update operations (health, enabled, quota)."""

    def test_set_provider_health(self):
        """set_provider_health memperbarui status kesehatan."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")
        registry.set_provider_health("p1", HealthStatus.RATE_LIMITED, timestamp=1000.0)
        status, ts = registry.get_provider_health("p1")
        assert status == HealthStatus.RATE_LIMITED
        assert ts == 1000.0

    def test_mark_healthy(self):
        """mark_healthy memperbarui status ke HEALTHY."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")
        registry.mark_healthy("p1", timestamp=2000.0)
        status, ts = registry.get_provider_health("p1")
        assert status == HealthStatus.HEALTHY
        assert ts == 2000.0

    def test_mark_unavailable(self):
        """mark_unavailable memperbarui status ke UNAVAILABLE."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")
        registry.mark_unavailable("p1")
        status, _ = registry.get_provider_health("p1")
        assert status == HealthStatus.UNAVAILABLE

    def test_all_mark_methods(self):
        """Semua metode mark_* memperbarui status yang benar."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")

        mark_methods = [
            (registry.mark_healthy, HealthStatus.HEALTHY),
            (registry.mark_rate_limited, HealthStatus.RATE_LIMITED),
            (registry.mark_quota_exhausted, HealthStatus.QUOTA_EXHAUSTED),
            (registry.mark_auth_failed, HealthStatus.AUTH_FAILED),
            (registry.mark_unavailable, HealthStatus.UNAVAILABLE),
            (registry.mark_timeout, HealthStatus.TIMEOUT),
            (registry.mark_disabled, HealthStatus.DISABLED),
            (registry.mark_unknown, HealthStatus.UNKNOWN),
        ]

        for method, expected in mark_methods:
            method("p1")
            status, _ = registry.get_provider_health("p1")
            assert status == expected, f"Expected {expected}, got {status}"

    def test_set_provider_enabled(self):
        """set_provider_enabled memperbarui status enabled."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")
        registry.set_provider_enabled("p1", False)
        assert registry.is_provider_enabled("p1") is False
        registry.set_provider_enabled("p1", True)
        assert registry.is_provider_enabled("p1") is True

    def test_set_provider_quota(self):
        """set_provider_quota memperbarui status kuota."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")
        registry.set_provider_quota(
            "p1", QuotaStatus.QUOTA_AVAILABLE, limit=1000, usage=100
        )
        status, limit, usage = registry.get_provider_quota("p1")
        assert status == QuotaStatus.QUOTA_AVAILABLE
        assert limit == 1000
        assert usage == 100


class TestProviderRegistryDeleteAndUnknown:
    """Test penanganan delete (tidak ditemukan) dan provider unknown."""

    def test_get_provider_health_returns_unknown_for_nonexistent(self):
        """get_provider_health mengembalikan (UNKNOWN, 0.0) untuk provider tidak ada."""
        registry = ProviderRegistry()
        status, ts = registry.get_provider_health("ghost")
        assert status == HealthStatus.UNKNOWN
        assert ts == 0.0

    def test_get_provider_quota_returns_unknown_for_nonexistent(self):
        """get_provider_quota mengembalikan (UNKNOWN, None, 0) untuk provider tidak ada."""
        registry = ProviderRegistry()
        status, limit, usage = registry.get_provider_quota("ghost")
        assert status == QuotaStatus.QUOTA_UNKNOWN
        assert limit is None
        assert usage == 0

    def test_is_provider_enabled_returns_false_for_nonexistent(self):
        """is_provider_enabled mengembalikan False untuk provider tidak ada."""
        registry = ProviderRegistry()
        assert registry.is_provider_enabled("ghost") is False

    def test_set_provider_health_returns_silently_for_unknown(self):
        """set_provider_health tidak menimbulkan error untuk provider tidak ada."""
        registry = ProviderRegistry()
        registry.set_provider_health("ghost", HealthStatus.HEALTHY)
        # Tidak ada exception; provider tidak ada = no-op
        assert registry.get_provider("ghost") is None

    def test_set_provider_enabled_returns_silently_for_unknown(self):
        """set_provider_enabled tidak menimbulkan error untuk provider tidak ada."""
        registry = ProviderRegistry()
        registry.set_provider_enabled("ghost", True)
        assert registry.get_provider("ghost") is None


class TestProviderRegistryHealthStatusConsistency:
    """Test konsistensi HealthStatus."""

    def test_health_status_is_from_health_monitor(self):
        """HealthStatus yang digunakan ProviderRegistry berasal dari security.health_monitor."""
        from security.health_monitor import HealthStatus as CanonicalHealthStatus
        assert HealthStatus is CanonicalHealthStatus

    def test_all_eight_enum_values(self):
        """Kedelapan nilai enum tersedia dan dapat digunakan."""
        expected_values = {
            "HEALTHY", "RATE_LIMITED", "QUOTA_EXHAUSTED", "AUTH_FAILED",
            "UNAVAILABLE", "TIMEOUT", "DISABLED", "UNKNOWN",
        }
        actual_values = {member.name for member in HealthStatus}
        assert actual_values == expected_values

    def test_health_status_equality_with_enum(self):
        """Perbandingan enum-to-enum bekerja dengan benar."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")
        registry.set_provider_health("p1", HealthStatus.HEALTHY)
        status, _ = registry.get_provider_health("p1")
        assert status == HealthStatus.HEALTHY
        assert status != HealthStatus.UNHEALTHY if hasattr(HealthStatus, 'UNHEALTHY') else True

    def test_health_status_equality_with_value(self):
        """Perbandingan enum dengan string melalui .value bekerja."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")
        registry.set_provider_health("p1", HealthStatus.HEALTHY)
        status, _ = registry.get_provider_health("p1")
        assert status.value == "healthy"

    def test_health_status_not_equal_to_string_directly(self):
        """Enum standar tidak sama dengan string literal langsung."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")
        registry.set_provider_health("p1", HealthStatus.HEALTHY)
        status, _ = registry.get_provider_health("p1")
        # Standard Enum: HEALTHY == "healthy" -> False
        assert status != "healthy"


class TestProviderRegistryEdgeCases:
    """Test edge cases."""

    def test_negative_usage_is_clamped_to_zero(self):
        """Usage negatif di-clamp ke 0."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")
        registry.set_provider_quota(
            "p1", QuotaStatus.QUOTA_EXHAUSTED, usage=-50
        )
        _, _, usage = registry.get_provider_quota("p1")
        assert usage == 0

    def test_set_quota_available_with_limit(self):
        """set_quota_available menetapkan status dan limit."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")
        registry.set_quota_available("p1", limit=500)
        status, limit, usage = registry.get_provider_quota("p1")
        assert status == QuotaStatus.QUOTA_AVAILABLE
        assert limit == 500
        assert usage == 0

    def test_set_quota_exhausted_with_usage(self):
        """set_quota_exhausted menetapkan status dan usage."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")
        registry.set_quota_exhausted("p1", usage=999)
        status, _, usage = registry.get_provider_quota("p1")
        assert status == QuotaStatus.QUOTA_EXHAUSTED
        assert usage == 999

    def test_get_healthy_providers_filters_correctly(self):
        """get_healthy_providers hanya mengembalikan provider HEALTHY yang enabled."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="healthy1", provider_name="H1")
        registry.register_provider(provider_id="unhealthy1", provider_name="U1")
        registry.register_provider(provider_id="disabled1", provider_name="D1", enabled=False)

        registry.mark_healthy("healthy1")
        registry.mark_unavailable("unhealthy1")
        registry.mark_healthy("disabled1")

        healthy = registry.get_healthy_providers()
        healthy_ids = {p.provider_id for p in healthy}
        assert "healthy1" in healthy_ids
        assert "unhealthy1" not in healthy_ids
        assert "disabled1" not in healthy_ids

    def test_get_unhealthy_providers_filters_correctly(self):
        """get_unhealthy_providers hanya mengembalikan provider non-HEALTHY yang enabled."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="healthy1", provider_name="H1")
        registry.register_provider(provider_id="unhealthy1", provider_name="U1")

        registry.mark_healthy("healthy1")
        registry.mark_timeout("unhealthy1")

        unhealthy = registry.get_unhealthy_providers()
        unhealthy_ids = {p.provider_id for p in unhealthy}
        assert "healthy1" not in unhealthy_ids
        assert "unhealthy1" in unhealthy_ids

    def test_get_enabled_providers_by_priority(self):
        """get_enabled_providers_by_priority mengurutkan berdasarkan priority."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1", priority=3)
        registry.register_provider(provider_id="p2", provider_name="P2", priority=1)
        registry.register_provider(provider_id="p3", provider_name="P3", priority=2, enabled=False)

        enabled = registry.get_enabled_providers_by_priority()
        priorities = [p.priority for p in enabled]
        assert priorities == [1, 3]

    def test_get_providers_by_capability(self):
        """get_providers_by_capability mengembalikan provider yang mendukung capability."""
        registry = ProviderRegistry()
        registry.register_provider(
            provider_id="p1", provider_name="P1", capabilities={"chat", "completion"}
        )
        registry.register_provider(
            provider_id="p2", provider_name="P2", capabilities={"chat"}
        )
        registry.register_provider(
            provider_id="p3", provider_name="P3", capabilities={"embedding"}
        )

        chat_providers = registry.get_providers_by_capability("chat")
        chat_ids = {p.provider_id for p in chat_providers}
        assert "p1" in chat_ids
        assert "p2" in chat_ids
        assert "p3" not in chat_ids

    def test_cooldown_operations(self):
        """Operasi cooldown bekerja dengan benar."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="P1")

        registry.set_cooldown("p1", seconds=60.0, timestamp=1000.0)
        assert registry.is_in_cooldown("p1", check_time=1030.0) is True
        assert registry.is_in_cooldown("p1", check_time=1070.0) is False

    def test_repr_contains_provider_info(self):
        """__repr__ mengandung informasi provider."""
        registry = ProviderRegistry()
        registry.register_provider(provider_id="p1", provider_name="TestProvider")
        repr_str = repr(registry)
        assert "p1" in repr_str
        assert "TestProvider" in repr_str