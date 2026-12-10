#!/usr/bin/env python3
import sys
sys.path.insert(0, '/data/data/com.termux/files/home/agentic-ai-zero')

from providers.registry import ProviderRegistry, HealthStatus, QuotaStatus
from security.health_monitor import HealthMonitor
from security.quota_tracker import QuotaTracker
from router.smart_router import SmartRouter

print("Testing SmartRouter imports...")

# Test basic instantiation
registry = ProviderRegistry()
registry.register_provider(
    provider_id="freellmapi",
    provider_name="FreeLLMAPI",
    enabled=True,
    priority=1,
    capabilities={"chat", "completion"},
)

health_monitor = HealthMonitor()
health_monitor.mark_healthy("freellmapi")

quota_tracker = QuotaTracker()
quota_tracker.set_quota_available("freellmapi", limit=1000)

router = SmartRouter(registry, health_monitor, quota_tracker)

print("Router created:", router)

# Test route
selected = router.route("chat")
print("Selected:", selected.provider_id if selected else None)

print("All imports and basic functionality work!")