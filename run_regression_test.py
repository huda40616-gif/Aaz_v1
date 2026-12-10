#!/usr/bin/env python3
"""Regression test after HealthStatus consolidation."""
import sys
import traceback

sys.path.insert(0, '/data/data/com.termux/files/home/agentic-ai-zero')
import os
os.chdir('/data/data/com.termux/files/home/agentic-ai-zero')

print("=" * 60)
print("REGRESSION TEST: HealthStatus Consolidation")
print("=" * 60)

results = []

def run_test(name, test_func):
    try:
        test_func()
        results.append((name, "PASS", None))
        print("PASS: " + name)
    except AssertionError as e:
        results.append((name, "FAIL", str(e)))
        print("FAIL: " + name + " - " + str(e))
    except Exception as e:
        results.append((name, "ERROR", str(e)))
        print("ERROR: " + name + " - " + str(e))
        traceback.print_exc()

# ============ TESTS ============

def test_import_registry():
    """Test ProviderRegistry imports correctly."""
    from providers.registry import ProviderRegistry, ProviderInfo, HealthStatus, QuotaStatus
    assert HealthStatus is not None
    assert ProviderRegistry is not None
    assert ProviderInfo is not None
    assert QuotaStatus is not None

def test_import_health_monitor():
    """Test HealthMonitor imports correctly."""
    from security.health_monitor import HealthMonitor, HealthStatus
    assert HealthMonitor is not None
    assert HealthStatus is not None

def test_import_smart_router():
    """Test SmartRouter imports correctly."""
    from router.smart_router import SmartRouter
    from security.health_monitor import HealthStatus
    assert SmartRouter is not None
    assert HealthStatus is not None

def test_enum_values_match():
    """Test both enum sources have same values."""
    from security.health_monitor import HealthStatus as HM_HealthStatus
    # Check all 8 values exist
    expected = ["HEALTHY", "RATE_LIMITED", "QUOTA_EXHAUSTED", "AUTH_FAILED", 
                "UNAVAILABLE", "TIMEOUT", "DISABLED", "UNKNOWN"]
    for val in expected:
        assert hasattr(HM_HealthStatus, val), f"Missing {val}"
    # Check string values
    assert HM_HealthStatus.HEALTHY.value == "healthy"
    assert HM_HealthStatus.UNKNOWN.value == "unknown"

def test_provider_registry_operations():
    """Test ProviderRegistry CRUD operations with HealthStatus."""
    from providers.registry import ProviderRegistry, HealthStatus
    from security.health_monitor import HealthStatus as HM_HealthStatus
    
    registry = ProviderRegistry()
    
    # Register provider
    registry.register_provider(
        provider_id="test_provider",
        provider_name="Test Provider",
        enabled=True,
        priority=1,
        model_id="test-model",
        capabilities={"chat", "completion"},
    )
    
    provider = registry.get_provider("test_provider")
    assert provider is not None
    assert provider.provider_id == "test_provider"
    
    # Test health status operations
    registry.set_provider_health("test_provider", HM_HealthStatus.HEALTHY)
    health, ts = registry.get_provider_health("test_provider")
    assert health == HM_HealthStatus.HEALTHY
    
    registry.set_provider_health("test_provider", HM_HealthStatus.RATE_LIMITED)
    health, ts = registry.get_provider_health("test_provider")
    assert health == HM_HealthStatus.RATE_LIMITED
    
    registry.set_provider_health("test_provider", HM_HealthStatus.UNAVAILABLE)
    health, ts = registry.get_provider_health("test_provider")
    assert health == HM_HealthStatus.UNAVAILABLE

def test_health_monitor_operations():
    """Test HealthMonitor operations."""
    from security.health_monitor import HealthMonitor, HealthStatus
    
    monitor = HealthMonitor()
    
    # Test all marker methods
    monitor.mark_healthy("p1")
    assert monitor.get_status("p1")[0] == HealthStatus.HEALTHY
    
    monitor.mark_rate_limited("p2")
    assert monitor.get_status("p2")[0] == HealthStatus.RATE_LIMITED
    
    monitor.mark_quota_exhausted("p3")
    assert monitor.get_status("p3")[0] == HealthStatus.QUOTA_EXHAUSTED
    
    monitor.mark_auth_failed("p4")
    assert monitor.get_status("p4")[0] == HealthStatus.AUTH_FAILED
    
    monitor.mark_unavailable("p5")
    assert monitor.get_status("p5")[0] == HealthStatus.UNAVAILABLE
    
    monitor.mark_timeout("p6")
    assert monitor.get_status("p6")[0] == HealthStatus.TIMEOUT
    
    monitor.mark_disabled("p7")
    assert monitor.get_status("p7")[0] == HealthStatus.DISABLED
    
    monitor.mark_unknown("p8")
    assert monitor.get_status("p8")[0] == HealthStatus.UNKNOWN
    
    # Test is_healthy/is_unhealthy
    monitor.mark_healthy("test")
    assert monitor.is_healthy("test") == True
    assert monitor.is_unhealthy("test") == False
    
    monitor.mark_unavailable("test2")
    assert monitor.is_healthy("test2") == False
    assert monitor.is_unhealthy("test2") == True

def test_smart_router_integration():
    """Test SmartRouter with consolidated HealthStatus."""
    from router.smart_router import SmartRouter
    from providers.registry import ProviderRegistry
    from security.health_monitor import HealthMonitor, HealthStatus
    from security.quota_tracker import QuotaTracker
    
    registry = ProviderRegistry()
    registry.register_provider(
        provider_id="freellmapi",
        provider_name="FreeLLMAPI",
        enabled=True,
        priority=1,
        capabilities={"chat", "completion"},
    )
    registry.register_provider(
        provider_id="llama_cpp",
        provider_name="LocalLLMProvider",
        enabled=True,
        priority=2,
        capabilities={"chat"},
    )
    
    health_monitor = HealthMonitor()
    health_monitor.mark_healthy("freellmapi")
    health_monitor.mark_healthy("llama_cpp")
    
    quota_tracker = QuotaTracker()
    quota_tracker.set_quota_limit("freellmapi", limit=1000)
    quota_tracker.set_quota_limit("llama_cpp", limit=500)
    
    router = SmartRouter(registry, health_monitor, quota_tracker)
    
    # Test routing
    selected = router.route("chat")
    assert selected is not None
    assert selected.provider_id == "freellmapi"
    
    # Test unhealthy skip
    health_monitor.mark_unavailable("freellmapi")
    selected = router.route("chat")
    assert selected is not None
    assert selected.provider_id == "llama_cpp"
    
    # Test quota skip
    health_monitor.mark_healthy("freellmapi")
    quota_tracker.set_quota_exhausted("freellmapi", usage=1000)
    selected = router.route("chat")
    assert selected is not None
    assert selected.provider_id == "llama_cpp"

def test_enum_string_compatibility():
    """Test enum string value compatibility."""
    from security.health_monitor import HealthStatus
    
    # Standard Enum (not str,Enum) - .value gives string
    assert HealthStatus.HEALTHY.value == "healthy"
    assert HealthStatus.UNKNOWN.value == "unknown"
    
    # Comparison with string
    assert HealthStatus.HEALTHY.value == "healthy"
    assert HealthStatus.HEALTHY != "healthy"  # Enum != string (correct behavior)
    assert HealthStatus.HEALTHY == HealthStatus.HEALTHY  # Enum == Enum

def test_no_circular_import():
    """Test no circular import between modules."""
    import providers.registry
    import security.health_monitor
    import router.smart_router
    
    # All modules should load without error
    assert providers.registry is not None
    assert security.health_monitor is not None
    assert router.smart_router is not None

# ============ RUN ALL TESTS ============

tests = [
    ("test_import_registry", test_import_registry),
    ("test_import_health_monitor", test_import_health_monitor),
    ("test_import_smart_router", test_import_smart_router),
    ("test_enum_values_match", test_enum_values_match),
    ("test_provider_registry_operations", test_provider_registry_operations),
    ("test_health_monitor_operations", test_health_monitor_operations),
    ("test_smart_router_integration", test_smart_router_integration),
    ("test_enum_string_compatibility", test_enum_string_compatibility),
    ("test_no_circular_import", test_no_circular_import),
]

print("Running regression tests...\n")
for name, func in tests:
    run_test(name, func)

# ============ SUMMARY ============
print("\n" + "=" * 60)
print("REGRESSION TEST SUMMARY")
print("=" * 60)

passed = sum(1 for _, r, _ in results if r == "PASS")
failed = sum(1 for _, r, _ in results if r == "FAIL")
errors = sum(1 for _, r, _ in results if r == "ERROR")

for name, status, msg in results:
    print("  " + name + ": " + status)

print("\nTOTAL: " + str(len(results)) + " tests")
print("  PASS: " + str(passed))
print("  FAIL: " + str(failed))
print("  ERROR: " + str(errors))

# Check git status
import subprocess
git_result = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True)
print("\n" + "=" * 60)
print("GIT STATUS (file changes):")
if git_result.stdout.strip():
    print(git_result.stdout)
else:
    print("  No files changed by test execution.")

# Show diff of the fix
print("\n" + "=" * 60)
print("DIFF OF CHANGE (providers/registry.py):")
print("=" * 60)
diff_result = subprocess.run(["git", "diff", "providers/registry.py"], capture_output=True, text=True)
print(diff_result.stdout if diff_result.stdout else "  No diff output")

# Final verdict
if failed == 0 and errors == 0:
    print("\n" + "=" * 60)
    print("REGRESSION TEST RESULT: PASS")
    print("=" * 60)
    sys.exit(0)
else:
    print("\n" + "=" * 60)
    print("REGRESSION TEST RESULT: FAIL")
    print("=" * 60)
    sys.exit(1)