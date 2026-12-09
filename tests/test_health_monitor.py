"""Unit tests untuk HealthMonitor.

Cakupan:
- Inisialisasi HealthMonitor
- Read status (default UNKNOWN)
- Update status (update_status)
- Marker methods (mark_healthy, mark_rate_limited, dll.)
- Transisi status (is_healthy/is_unhealthy/is_unknown)
- Penanganan provider tidak dikenal (get_status UNKNOWN)
- Penanganan input tidak valid (update_status dengan nilai non-HealthStatus)

Semua tes menggunakan data sintetis, tidak memanggil API eksternal,
dan tidak bergantung pada provider produksi.
"""

import pytest

from security.health_monitor import HealthMonitor, HealthStatus


class TestHealthMonitorInitialization:
    def test_monitor_can_be_instantiated(self):
        monitor = HealthMonitor()
        assert monitor is not None

    def test_initial_status_is_unknown(self):
        monitor = HealthMonitor()
        status, ts = monitor.get_status("p1")
        assert status == HealthStatus.UNKNOWN
        assert ts == 0.0

    def test_is_healthy_is_unhealthy_is_unknown_default(self):
        monitor = HealthMonitor()
        assert monitor.is_healthy("p1") is False
        assert monitor.is_unhealthy("p1") is True
        assert monitor.is_unknown("p1") is True


class TestHealthMonitorReadAndUpdate:
    def test_update_and_get_status(self):
        monitor = HealthMonitor()
        monitor.update_status("p1", HealthStatus.HEALTHY, timestamp=1000.0)
        status, ts = monitor.get_status("p1")
        assert status == HealthStatus.HEALTHY
        assert ts == 1000.0

    def test_get_status_unknown_provider(self):
        monitor = HealthMonitor()
        status, ts = monitor.get_status("missing")
        assert status == HealthStatus.UNKNOWN
        assert ts == 0.0

    def test_get_all_statuses(self):
        monitor = HealthMonitor()
        monitor.update_status("p1", HealthStatus.HEALTHY)
        monitor.update_status("p2", HealthStatus.RATE_LIMITED)
        all_statuses = monitor.get_all_statuses()
        assert len(all_statuses) == 2
        assert all_statuses["p1"][0] == HealthStatus.HEALTHY
        assert all_statuses["p2"][0] == HealthStatus.RATE_LIMITED


class TestHealthMonitorTransitions:
    def test_transition_healthy_to_unhealthy(self):
        monitor = HealthMonitor()
        monitor.mark_healthy("p1")
        assert monitor.is_healthy("p1") is True
        assert monitor.is_unhealthy("p1") is False
        monitor.mark_unavailable("p1")
        assert monitor.is_healthy("p1") is False
        assert monitor.is_unhealthy("p1") is True

    def test_transition_unknown_to_healthy(self):
        monitor = HealthMonitor()
        monitor.mark_unknown("p1")
        assert monitor.is_unknown("p1") is True
        monitor.mark_healthy("p1")
        assert monitor.is_healthy("p1") is True
        assert monitor.is_unknown("p1") is False

    def test_transition_healthy_to_unknown(self):
        monitor = HealthMonitor()
        monitor.mark_healthy("p1")
        assert monitor.is_healthy("p1") is True
        monitor.mark_unknown("p1")
        assert monitor.is_unknown("p1") is True
        assert monitor.is_healthy("p1") is False


class TestHealthMonitorMarkerMethods:
    def test_mark_methods_set_expected_status(self):
        monitor = HealthMonitor()
        marker_map = {
            "mark_healthy": HealthStatus.HEALTHY,
            "mark_rate_limited": HealthStatus.RATE_LIMITED,
            "mark_quota_exhausted": HealthStatus.QUOTA_EXHAUSTED,
            "mark_auth_failed": HealthStatus.AUTH_FAILED,
            "mark_unavailable": HealthStatus.UNAVAILABLE,
            "mark_timeout": HealthStatus.TIMEOUT,
            "mark_disabled": HealthStatus.DISABLED,
            "mark_unknown": HealthStatus.UNKNOWN,
        }
        for i, (method_name, expected) in enumerate(marker_map.items()):
            method = getattr(monitor, method_name)
            method(f"p{i}")
            status, _ = monitor.get_status(f"p{i}")
            assert status == expected, f"{method_name} failed: expected {expected}, got {status}"


class TestHealthMonitorAllEnumValues:
    def test_all_eight_health_status_values(self):
        monitor = HealthMonitor()
        statuses = [
            HealthStatus.HEALTHY,
            HealthStatus.RATE_LIMITED,
            HealthStatus.QUOTA_EXHAUSTED,
            HealthStatus.AUTH_FAILED,
            HealthStatus.UNAVAILABLE,
            HealthStatus.TIMEOUT,
            HealthStatus.DISABLED,
            HealthStatus.UNKNOWN,
        ]
        for i, status in enumerate(statuses):
            provider_id = f"p{i}"
            monitor.update_status(provider_id, status)
            result_status, _ = monitor.get_status(provider_id)
            assert result_status == status

    def test_mark_methods_cover_all_values(self):
        monitor = HealthMonitor()
        marker_map = {
            "mark_healthy": HealthStatus.HEALTHY,
            "mark_rate_limited": HealthStatus.RATE_LIMITED,
            "mark_quota_exhausted": HealthStatus.QUOTA_EXHAUSTED,
            "mark_auth_failed": HealthStatus.AUTH_FAILED,
            "mark_unavailable": HealthStatus.UNAVAILABLE,
            "mark_timeout": HealthStatus.TIMEOUT,
            "mark_disabled": HealthStatus.DISABLED,
            "mark_unknown": HealthStatus.UNKNOWN,
        }
        for i, (method_name, expected) in enumerate(marker_map.items()):
            method = getattr(monitor, method_name)
            method(f"p{i}")
            status, _ = monitor.get_status(f"p{i}")
            assert status == expected


class TestHealthMonitorInvalidInput:
    def test_non_health_status_value_stored_as_is(self):
        """update_status menerima nilai non-HealthStatus (string) tanpa validasi."""
        monitor = HealthMonitor()
        monitor.update_status("p1", "healthy")  # string, bukan HealthStatus member
        status, _ = monitor.get_status("p1")
        # Enum != string, sehingga perbandingan dengan HealthStatus.HEALTHY gagal
        assert status != HealthStatus.HEALTHY


class TestHealthMonitorConstructorWithRegistry:
    def test_monitor_with_none_registry(self):
        monitor = HealthMonitor(registry=None)
        assert monitor is not None


class TestHealthMonitorUnknownProviderQueries:
    def test_queries_on_never_seen_provider(self):
        monitor = HealthMonitor()
        status, ts = monitor.get_status("ghost")
        assert status == HealthStatus.UNKNOWN
        assert ts == 0.0
        assert monitor.is_healthy("ghost") is False
        assert monitor.is_unhealthy("ghost") is True
        assert monitor.is_unknown("ghost") is True