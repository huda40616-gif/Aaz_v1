#!/usr/bin/env python3
import sys
sys.path.insert(0, '/data/data/com.termux/files/home/agentic-ai-zero')

print("Testing Phase 2 Router Foundation...")
print()

# Test 1: Provider Registry
print("1. Testing Provider Registry...")
try:
    from providers.registry import ProviderRegistry, ProviderInfo, HealthStatus, QuotaStatus
    registry = ProviderRegistry()
    registry.register_provider(
        provider_id="freellmapi",
        provider_name="FreeLLMAPI",
        enabled=True,
        priority=1,
        model_id="gpt-3.5-turbo",
        capabilities={"chat", "completion"},
    )
    provider = registry.get_provider("freellmapi")
    assert provider is not None
    assert provider.enabled == True
    assert provider.capabilities == {"chat", "completion"}
    
    # Test health methods
    registry.set_provider_health("freellmapi", HealthStatus.HEALTHY)
    health, ts = registry.get_provider_health("freellmapi")
    assert health == HealthStatus.HEALTHY
    
    # Test quota methods
    registry.set_provider_quota("freellmapi", QuotaStatus.QUOTA_AVAILABLE, limit=1000, usage=50)
    quota_status, limit, usage = registry.get_provider_quota("freellmapi")
    assert quota_status == QuotaStatus.QUOTA_AVAILABLE
    assert limit == 1000
    assert usage == 50
    
    # Test enabled state
    registry.set_provider_enabled("freellmapi", False)
    assert registry.is_provider_enabled("freellmapi") == False
    
    print("   ✓ Provider Registry OK")
except Exception as e:
    print(f"   ✗ Provider Registry FAILED: {e}")

print()

# Test 2: Health Monitor
print("2. Testing Health Monitor...")
try:
    from security.health_monitor import HealthMonitor, HealthStatus
    monitor = HealthMonitor()
    
    # Test update_status
    monitor.update_status("provider1", HealthStatus.HEALTHY, timestamp=1000.0)
    status, ts = monitor.get_status("provider1")
    assert status == HealthStatus.HEALTHY
    assert ts == 1000.0
    
    # Test all marker methods
    monitor.mark_healthy("p1")
    assert monitor.is_healthy("p1") == True
    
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
    
    monitor.mark_unknown("test3")
    assert monitor.is_unknown("test3") == True
    
    print("   ✓ Health Monitor OK")
except Exception as e:
    print(f"   ✗ Health Monitor FAILED: {e}")

print()

# Test 3: Quota Tracker
print("3. Testing Quota Tracker...")
try:
    from security.quota_tracker import QuotaTracker, QuotaStatus
    tracker = QuotaTracker()
    
    # Test record_request
    tracker.record_request("provider1", estimated_tokens=50)
    status, limit, usage = tracker.get_status("provider1")
    assert usage == 1
    assert status == QuotaStatus.QUOTA_AVAILABLE  # No limit, so available
    
    # Test set_quota_limit
    tracker.set_quota_limit("provider1", limit=200)
    status, limit, usage = tracker.get_status("provider1")
    assert limit == 200
    assert usage == 1
    
    # Test set_quota_available
    tracker.set_quota_available("provider2")
    status, _, _ = tracker.get_status("provider2")
    assert status == QuotaStatus.QUOTA_AVAILABLE
    
    # Test set_quota_exhausted
    tracker.set_quota_exhausted("provider3", usage=50)
    status, _, _ = tracker.get_status("provider3")
    assert status == QuotaStatus.QUOTA_EXHAUSTED
    
    # Test set_quota_unknown
    tracker.set_quota_unknown("provider4")
    status, _, _ = tracker.get_status("provider4")
    assert status == QuotaStatus.QUOTA_UNKNOWN
    
    # Test is_quota_*
    assert tracker.is_quota_available("provider2") == True
    assert tracker.is_quota_exhausted("provider3") == True
    assert tracker.is_quota_unknown("provider4") == True
    
    # Test reset_usage
    assert tracker.reset_usage("provider1", confirm=True) == True
    status, limit, usage = tracker.get_status("provider1")
    assert usage == 0
    assert status == QuotaStatus.QUOTA_AVAILABLE
    
    # reset_usage without confirm should fail
    assert tracker.reset_usage("provider1", confirm=False) == False
    
    print("   ✓ Quota Tracker OK")
except Exception as e:
    print(f"   ✗ Quota Tracker FAILED: {e}")

print()

# Test 4: Smart Router
print("4. Testing Smart Router...")
try:
    from router.smart_router import SmartRouter
    from providers.registry import ProviderRegistry
    from security.health_monitor import HealthMonitor, HealthStatus
    from security.quota_tracker import QuotaTracker, QuotaStatus
    
    # Set up registry
    registry = ProviderRegistry()
    registry.register_provider(
        provider_id="freellmapi",
        provider_name="FreeLLMAPI",
        enabled=True,
        priority=1,
        model_id="gpt-3.5-turbo",
        capabilities={"chat", "completion"},
    )
    registry.register_provider(
        provider_id="llama_cpp",
        provider_name="LocalLLMProvider",
        enabled=True,
        priority=2,
        model_id="llama-2-7b",
        capabilities={"chat"},
    )
    
    # Set up health monitor
    health_monitor = HealthMonitor()
    health_monitor.mark_healthy("freellmapi")
    health_monitor.mark_healthy("llama_cpp")
    
    # Set up quota tracker
    quota_tracker = QuotaTracker()
    quota_tracker.set_quota_available("freellmapi", limit=1000)
    quota_tracker.set_quota_available("llama_cpp", limit=500)
    
    # Create router
    router = SmartRouter(registry, health_monitor, quota_tracker)
    
    # Test route with capability "chat" should select freellmapi (priority 1)
    selected = router.route("chat")
    assert selected is not None
    assert selected.provider_id == "freellmapi"
    assert selected.provider_name == "FreeLLMAPI"
    assert selected.priority == 1
    print("   ✓ Route selects highest priority provider with capability")
    
    # Test route with capability "completion" should select freellmapi only
    selected = router.route("completion")
    assert selected is not None
    assert selected.provider_id == "freellmapi"
    print("   ✓ Route filters by capability match")
    
    # Test skip unhealthy provider
    health_monitor.mark_unavailable("freellmapi")
    selected = router.route("chat")
    assert selected is not None
    assert selected.provider_id == "llama_cpp"
    print("   ✓ Route skips unhealthy provider")
    
    # Test skip exhausted quota
    health_monitor.mark_healthy("freellmapi")  # restore
    quota_tracker.set_quota_exhausted("freellmapi", usage=999)
    selected = router.route("chat")
    assert selected is not None
    assert selected.provider_id == "llama_cpp"
    print("   ✓ Route skips exhausted quota provider")
    
    # Test returns None when no provider available
    health_monitor.mark_unavailable("llama_cpp")
    selected = router.route("chat")
    assert selected is None
    print("   ✓ Route returns None when no provider available")
    
    # Test fallback selection
    fallback = router.select_fallback(
        excluded_provider_id="freellmapi",
        capability="chat",
    )
    assert fallback is not None
    assert fallback.provider_id == "llama_cpp"
    print("   ✓ Fallback selection works")
    
    # Test get available providers
    available = router.get_available_providers("chat")
    assert len(available) >= 1
    ids = [p.provider_id for p in available]
    assert "freellmapi" in ids
    print("   ✓ Get available providers works")
    
    print("   ✓ Smart Router OK")
except Exception as e:
    print(f"   ✗ Smart Router FAILED: {e}")
    import traceback
    traceback.print_exc()

print()
print("=" * 50)
print("Phase 2 Router Foundation verification complete!")
print("=" * 50)