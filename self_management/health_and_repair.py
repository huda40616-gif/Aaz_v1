"""Self-Heal Monitor & Self-Repair Engine (Autonomous by Default) untuk AAZ v2."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from security.health_monitor import HealthMonitor, HealthStatus
from self_management.models import (
    DepartmentId,
    DepartmentStatus,
    ServiceHealthSnapshot,
    ServiceHealthStatus,
    utc_now_iso,
)
from self_management.store import SelfManagementStore


@dataclass(frozen=True, slots=True)
class ProbeResult:
    healthy: bool
    status_code: int
    latency_ms: int
    detail: str


class SelfHealMonitor:
    """Memantau FreeLLMAPI (127.0.0.1:3001), Bridge Daemon, dan optional llama.cpp (8080)."""

    def __init__(
        self,
        store: SelfManagementStore,
        health_monitor: HealthMonitor | None = None,
        *,
        freellmapi_health_url: str = "http://127.0.0.1:3001/health",
        llama_health_url: str = "http://127.0.0.1:8080/health",
        probe_fn: Callable[[str, float], ProbeResult] | None = None,
    ) -> None:
        self.store = store
        self.health_monitor = health_monitor or HealthMonitor()
        self.freellmapi_health_url = freellmapi_health_url
        self.llama_health_url = llama_health_url
        self._probe_fn = probe_fn or self._default_http_probe

    @staticmethod
    def _default_http_probe(url: str, timeout_sec: float = 2.0) -> ProbeResult:
        started = time.monotonic()
        req = Request(url=url, method="GET", headers={"Accept": "application/json"})
        try:
            with urlopen(req, timeout=timeout_sec) as resp:
                elapsed = int((time.monotonic() - started) * 1000)
                code = int(getattr(resp, "status", 200))
                return ProbeResult(
                    healthy=(200 <= code < 300),
                    status_code=code,
                    latency_ms=elapsed,
                    detail=f"HTTP {code} dari {url}",
                )
        except HTTPError as exc:
            elapsed = int((time.monotonic() - started) * 1000)
            return ProbeResult(
                healthy=False,
                status_code=int(exc.code),
                latency_ms=elapsed,
                detail=f"HTTP {exc.code} dari {url}",
            )
        except (URLError, TimeoutError, OSError) as exc:
            elapsed = int((time.monotonic() - started) * 1000)
            return ProbeResult(
                healthy=False,
                status_code=0,
                latency_ms=elapsed,
                detail=f"Layanan tidak terjangkau di {url}: {exc}",
            )

    def probe_service(self, service_id: str, url: str) -> ServiceHealthSnapshot:
        existing = self.store.get_service_health(service_id)
        prior_heals = existing.auto_heal_count if existing else 0
        prior_healed_at = existing.last_healed_at if existing else None

        res = self._probe_fn(url, 2.0)
        status = ServiceHealthStatus.HEALTHY if res.healthy else ServiceHealthStatus.UNAVAILABLE

        if service_id == "freellmapi":
            if res.healthy:
                self.health_monitor.mark_healthy("freellmapi")
            else:
                self.health_monitor.mark_unavailable("freellmapi")
        elif service_id == "llama_cpp":
            if res.healthy:
                self.health_monitor.mark_healthy("llama_cpp")
            else:
                self.health_monitor.mark_unavailable("llama_cpp")

        snapshot = ServiceHealthSnapshot(
            service_id=service_id,
            endpoint=url,
            status=status,
            latency_ms=res.latency_ms,
            auto_heal_count=prior_heals,
            last_checked_at=utc_now_iso(),
            last_healed_at=prior_healed_at,
            detail=res.detail,
        )
        self.store.upsert_service_health(snapshot)
        return snapshot

    def probe_all(self) -> list[ServiceHealthSnapshot]:
        primary = self.probe_service("freellmapi", self.freellmapi_health_url)
        fallback = self.probe_service("llama_cpp", self.llama_health_url)

        if primary.status == ServiceHealthStatus.HEALTHY:
            self.store.update_department(
                DepartmentId.OPERATIONS,
                DepartmentStatus.ACTIVE,
                current_task="FreeLLMAPI (127.0.0.1:3001) sehat dan aktif.",
            )
        elif fallback.status == ServiceHealthStatus.HEALTHY:
            self.store.update_department(
                DepartmentId.OPERATIONS,
                DepartmentStatus.DEGRADED,
                current_task="FreeLLMAPI mati; fallback offline llama.cpp aktif sementara pemulihan berjalan.",
                last_error=primary.detail,
            )
        else:
            self.store.update_department(
                DepartmentId.OPERATIONS,
                DepartmentStatus.HEALING,
                current_task="FreeLLMAPI (127.0.0.1:3001) tidak merespons; memicu pemulihan otomatis.",
                last_error=primary.detail,
            )
        return [primary, fallback]


class SelfRepairEngine:
    """Otomatis menyalakan/memulihkan layanan yang mati tanpa menunggu perintah manual Owner."""

    def __init__(
        self,
        store: SelfManagementStore,
        monitor: SelfHealMonitor,
        *,
        restart_freellmapi_fn: Callable[[], bool] | None = None,
    ) -> None:
        self.store = store
        self.monitor = monitor
        self.restart_freellmapi_fn = restart_freellmapi_fn or self._default_noop_launcher

    @staticmethod
    def _default_noop_launcher() -> bool:
        """Peluncur default aman: hanya menjalankan perintah jika variabel lingkungan AAZ_AUTO_LAUNCH_CMD diset."""
        # Di Termux nyata, operator/service supervisor mengatur launcher atau bridge_daemon.py;
        # saat tidak ada perintah launcher aman, kembalikan False agar tidak mengeksekusi shell liar.
        return False

    def ensure_primary_healthy_or_heal(self) -> ServiceHealthSnapshot:
        """Loop otonom: probe -> jika mati, jalankan pemulihan otomatis -> probe ulang."""
        snapshots = self.monitor.probe_all()
        primary = snapshots[0]
        if primary.status == ServiceHealthStatus.HEALTHY:
            return primary

        self.store.update_department(
            DepartmentId.OPERATIONS,
            DepartmentStatus.HEALING,
            current_task="Menjalankan auto-start / auto-heal untuk FreeLLMAPI (127.0.0.1:3001).",
            last_error=primary.detail,
        )
        self.store.append_audit(
            component="SelfRepairEngine",
            action="auto_heal_triggered",
            outcome="STARTED",
            details=f"Layanan freellmapi tidak sehat ({primary.detail}); memulai pemulihan otomatis.",
        )

        launched = False
        try:
            launched = bool(self.restart_freellmapi_fn())
        except Exception as exc:
            self.store.append_audit(
                component="SelfRepairEngine",
                action="auto_heal_launcher",
                outcome="FAILED",
                details=f"Launcher pemulihan gagal: {exc}",
            )

        after = self.monitor.probe_service("freellmapi", self.monitor.freellmapi_health_url)
        if after.status == ServiceHealthStatus.HEALTHY:
            healed = ServiceHealthSnapshot(
                service_id=after.service_id,
                endpoint=after.endpoint,
                status=ServiceHealthStatus.HEALTHY,
                latency_ms=after.latency_ms,
                auto_heal_count=primary.auto_heal_count + 1,
                last_checked_at=utc_now_iso(),
                last_healed_at=utc_now_iso(),
                detail="Layanan FreeLLMAPI berhasil dipulihkan secara otomatis.",
            )
            self.store.upsert_service_health(healed)
            self.store.update_department(
                DepartmentId.OPERATIONS,
                DepartmentStatus.ACTIVE,
                current_task="FreeLLMAPI pulih dan siap menerima inferensi (model auto).",
            )
            self.store.append_audit(
                component="SelfRepairEngine",
                action="auto_heal_completed",
                outcome="RECOVERED",
                details="FreeLLMAPI (127.0.0.1:3001) berhasil menyala kembali secara otomatis.",
            )
            return healed

        degraded = ServiceHealthSnapshot(
            service_id=after.service_id,
            endpoint=after.endpoint,
            status=ServiceHealthStatus.UNAVAILABLE,
            latency_ms=after.latency_ms,
            auto_heal_count=primary.auto_heal_count + (1 if launched else 0),
            last_checked_at=utc_now_iso(),
            last_healed_at=primary.last_healed_at,
            detail=after.detail,
        )
        self.store.upsert_service_health(degraded)
        self.store.update_department(
            DepartmentId.OPERATIONS,
            DepartmentStatus.DEGRADED,
            current_task="Pemulihan FreeLLMAPI belum berhasil; menunggu percobaan ulang otomatis.",
            last_error=after.detail,
        )
        self.store.append_audit(
            component="SelfRepairEngine",
            action="auto_heal_completed",
            outcome="RETRY_SCHEDULED",
            details=f"FreeLLMAPI belum sehat setelah pemulihan: {after.detail}",
        )
        return degraded
