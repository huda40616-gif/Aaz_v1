#!/usr/bin/env python3
"""Verify all Phase 2 components import correctly."""
import sys
import os

# Add project root to path
sys.path.insert(0, '/data/data/com.termux/files/home/agentic-ai-zero')

tests_passed = 0
tests_failed = 0

# Test 1: Provider Registry imports
print("=" * 60)
print("TEST 1: Provider Registry imports")
try:
    from providers.registry import ProviderRegistry, ProviderInfo, HealthStatus, QuotaStatus, get_default_registry, init_default_registry
    print("  OK ProviderRegistry imported successfully")
    tests_passed += 1
except Exception as e:
    print(f"  FAIL Failed to import ProviderRegistry: {e}")
    tests_failed += 1

# Test 2: Health Monitor imports
print("=" * 60)
print("TEST 2: Health Monitor imports")
try:
    from security.health_monitor import HealthMonitor, HealthStatus
    print("  OK HealthMonitor imported successfully")
    tests_passed += 1
except Exception as e:
    print(f"  FAIL Failed to import HealthMonitor: {e}")
    tests_failed += 1

# Test 3: Quota Tracker imports
print("=" * 60)
print("TEST 3: Quota Tracker imports")
try:
    from security.quota_tracker import QuotaTracker, QuotaStatus
    print("  OK QuotaTracker imported successfully")
    tests_passed += 1
except Exception as e:
    print(f"  FAIL Failed to import QuotaTracker: {e}")
    tests_failed += 1

# Test 4: Smart Router imports
print("=" * 60)
print("TEST 4: Smart Router imports")
try:
    from router.smart_router import SmartRouter
    print("  OK SmartRouter imported successfully")
    tests_passed += 1
except Exception as e:
    print(f"  FAIL Failed to import SmartRouter: {e}")
    tests_failed += 1

# Test 5: Router package imports
print("=" * 60)
print("TEST 5: Router package imports")
try:
    from router import SmartProviderRegistry, HealthMonitor, HealthStatus, QuotaTracker, QuotaStatus, SmartRouter
    print("  OK Router package imported successfully")
    tests_passed += 1
except Exception as e:
    print(f"  FAIL Failed to import Router package: {e}")
    tests_failed += 1

# Test 6: Verify SmartRouter instantiation
print("=" * 60)
print("TEST 6: SmartRouter instantiation")
try:
    from providers.registry import ProviderRegistry
    from security.health_monitor import HealthMonitor, HealthStatus
    from security.quota_tracker import QuotaTracker, QuotaStatus
    
    registry = ProviderRegistry()
    health_monitor = HealthMonitor()
    quota_tracker = QuotaTracker()
    
    router = SmartRouter(registry, health_monitor, quota_tracker)
    print("  OK SmartRouter instantiated successfully")
    print(f"  OK Policy: {router.POLICY}")
    tests_passed += 1
except Exception as e:
    print(f"  FAIL Failed to instantiate SmartRouter: {e}")
    import traceback
    traceback.print_exc()
    tests_failed += 1

# Test 7: Verify route method works basic
print("=" * 60)
print("TEST 7: SmartRouter.route() basic functionality")
try:
    from providers.registry import ProviderRegistry
    from security.health_monitor import HealthMonitor, HealthStatus
    from security.quota_tracker import QuotaTracker, QuotaStatus
    
    registry = ProviderRegistry()
    health_monitor = HealthMonitor()
    quota_tracker = QuotaTracker()
    
    # Register a test provider
    registry.register_provider(
        provider_id="test_provider",
        provider_name="Test Provider",
        enabled=True,
        priority=1,
        model_id="test-model",
        capabilities={"chat", "completion"},
    )
    
    # Mark as healthy
    health_monitor.mark_healthy("test_provider")
    
    # Set quota available
    quota_tracker.set_quota_available("test_provider", limit=100)
    
    router = SmartRouter(registry, health_monitor, quota_tracker)
    selected = router.route("chat")
    
    if selected is not None and selected.provider_id == "test_provider":
        print("  OK route() selected correct provider")
        tests_passed += 1
    else:
        print(f"  FAIL route() failed to select correct provider, got: {selected}")
        tests_failed += 1
except Exception as e:
    print(f"  FAIL Failed in route() test: {e}")
    import traceback
    traceback.print_exc()
    tests_failed += 1

# Test 8: Verify routing filters work
print("=" * 60)
print("TEST 8: Routing filters (health, quota, capability)")
try:
    from providers.registry import ProviderRegistry
    from security.health_monitor import HealthMonitor, HealthStatus
    from security.quota_tracker import QuotaTracker, QuotaStatus
    from router.smart_router import SmartRouter
    
    registry = ProviderRegistry()
    health_monitor = HealthMonitor()
    quota_tracker = QuotaTracker()
    
    # Register two providers
    registry.register_provider(
        provider_id="provider_a",
        provider_name="Provider A",
        enabled=True,
        priority=1,
        model_id="model-a",
        capabilities={"chat"},
    )
    registry.register_provider(
        provider_id="provider_b",
        provider_name="Provider B",
        enabled=True,
        priority=2,
        model_id="model-b",
        capabilities={"completion"},
    )
    
    # Mark A as healthy, B as unavailable
    health_monitor.mark_healthy("provider_a")
    health_monitor.mark_unavailable("provider_b")
    
    # Set A quota available, B exhausted
    quota_tracker.set_quota_available("provider_a", limit=100)
    quota_tracker.set_quota_exhausted("provider_b", usage=999)
    
    router = SmartRouter(registry, health_monitor, quota_tracker)
    selected = router.route("chat")
    
    if selected is not None and selected.provider_id == "provider_a":
        print("  OK Filtering works: selected healthy provider with available quota")
        tests_passed += 1
    else:
        print(f"  FAIL Filtering failed, selected: {selected}")
        tests_failed += 1
except Exception as e:
    print(f"  FAIL Failed filtering test: {e}")
    import traceback
    traceback.print_exc()
    tests_failed += 1

print("=" * 60)
print(f"RESULTS: {tests_passed} passed, {tests_failed} failed")
print("=" * 60)

sys.exit(0 if tests_failed == 0 else 1)