#!/usr/bin/env python3
import sys
import os

# Add project root to path
sys.path.insert(0, '/data/data/com.termux/files/home/agentic-ai-zero')

def test_all_imports():
    """Test that all Phase 2 components can be imported."""
    print("=" * 70)
    print("PHASE 2 ROUTER FOUNDATION — COMPREHENSIVE VERIFICATION")
    print("=" * 70)
    
    results = {}
    
    # Test 1: Provider Registry
    print("\n[1] Provider Registry...")
    try:
        from providers.registry import (
            ProviderRegistry, ProviderInfo, HealthStatus, QuotaStatus,
            get_default_registry, init_default_registry
        )
        registry = ProviderRegistry()
        # Register a test provider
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
        assert provider.enabled == True
        assert provider.priority == 1
        assert provider.capabilities == {"chat", "completion"}
        # Test health/status methods
        registry.set_provider_health("test_provider", HealthStatus.HEALTHY)
        health, timestamp = registry.get_provider_health("test_provider")
        assert health == HealthStatus.HEALTHY
        # Test quota methods
        registry.set_provider_quota("test_provider", QuotaStatus.QUOTA_AVAILABLE, limit=1000, usage=100)
        quota_status, limit, usage = registry.get_provider_quota("test_provider")
        assert quota_status == QuotaStatus.QUOTA_AVAILABLE
        assert limit == 1000
        assert usage == 100
        # Test enabled state
        registry.set_provider_enabled("test_provider", False)
        assert registry.is_provider_enabled("test_provider") == False
        # Test provider_exists
        assert registry.provider_exists("test_provider") == True
        assert registry.provider_exists("nonexistent") == False
        results['registry'] = True
        print("  OK All registry tests passed")
    except Exception as e:
        print(f"  FAIL Registry test: {e}")
        import traceback
        traceback.print_exc()
        results['registry'] = False
    
    # Test 2: Health Monitor
    print("\n[2] Health Monitor...")
    try:
        from security.health_monitor import HealthMonitor, HealthStatus
        monitor = HealthMonitor()
        # Test status update
        monitor.update_status("provider1", HealthStatus.HEALTHY, timestamp=1000.0)
        status, ts = monitor.get_status("provider1")
        assert status == HealthStatus.HEALTHY
        assert ts == 1000.0
        
        # Test marker methods
        monitor.mark_healthy("provider1")
        status, _ = monitor.get_status("provider1")
        assert status == HealthStatus.HEALTHY
        
        monitor.mark_rate_limited("provider2")
        status, _ = monitor.get_status("provider2")
        assert status == HealthStatus.RATE_LIMITED
        
        monitor.mark_quota_exhausted("provider3")
        status, _ = monitor.get_status("provider3")
        assert status == HealthStatus.QUOTA_EXHAUSTED
        
        monitor.mark_auth_failed("provider4")
        status, _ = monitor.get_status("provider4")
        assert status == HealthStatus.AUTH_FAILED
        
        monitor.mark_unavailable("provider5")
        status, _ = monitor.get_status("provider5")
        assert status == HealthStatus.UNAVAILABLE
        
        monitor.mark_timeout("provider6")
        status, _ = monitor.get_status("provider6")
        assert status == HealthStatus.TIMEOUT
        
        monitor.mark_disabled("provider7")
        status, _ = monitor.get_status("provider7")
        assert status == HealthStatus.DISABLED
        
        monitor.mark_unknown("provider8")
        status, _ = monitor.get_status("provider8")
        assert status == HealthStatus.UNKNOWN
        
        # Test is_healthy/is_unhealthy
        monitor.mark_healthy("test")
        assert monitor.is_healthy("test") == True
        assert monitor.is_unhealthy("test") == False
        
        monitor.mark_unavailable("test2")
        assert monitor.is_healthy("test2") == False
        assert monitor.is_unhealthy("test2") == True
        
        # Test is_unknown
        monitor.mark_unknown("test3")
        assert monitor.is_unknown("test3") == True
        
        results['health_monitor'] = True
        print("  OK All health monitor tests passed")
    except Exception as e:
        print(f"  FAIL Health monitor test: {e}")
        import traceback
        traceback.print_exc()
        results['health_monitor'] = False
    
    # Test 3: Quota Tracker
    print("\n[3] Quota Tracker...")
    try:
        from security.quota_tracker import QuotaTracker, QuotaStatus
        tracker = QuotaTracker()
        
        # Test record_request
        tracker.record_request("provider1", estimated_tokens=50)
        status, limit, usage = tracker.get_status("provider1")
        assert usage == 1
        # No limit set, status should be QUOTA_AVAILABLE
        assert status == QuotaStatus.QUOTA_AVAILABLE
        
        # Test set_quota_limit
        tracker.set_quota_limit("provider1", limit=200)
        status, limit, usage = tracker.get_status("provider1")
        assert limit == 200
        assert usage == 1
        # usage (1) < limit (200), so still available
        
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
        
        # Test reset_usage (with confirm)
        assert tracker.reset_usage("provider1", confirm=True) == True
        status, limit, usage = tracker.get_status("provider1")
        assert usage == 0
        assert status == QuotaStatus.QUOTA_AVAILABLE
        
        # reset_usage without confirm should fail
        assert tracker.reset_usage("provider1", confirm=False) == False
        
        results['quota_tracker'] = True
        print("  OK All quota tracker tests passed")
    except Exception as e:
        print(f"  FAIL Quota tracker test: {e}")
        import traceback
        traceback.print_exc()
        results['quota_tracker'] = False
    
    # Test 4: Smart Router
    print("\n[4] Smart Router...")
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
        
        # Test 4a: Route with capability "chat" should select freellmapi (priority 1)
        selected = router.route("chat")
        assert selected is not None
        assert selected.provider_id == "freellmapi"
        assert selected.provider_name == "FreeLLMAPI"
        assert selected.priority == 1
        print("  OK Route selects highest priority provider with capability")
        
        # Test 4b: Route with capability "completion" should select freellmapi only
        selected = router.route("completion")
        assert selected is not None
        assert selected.provider_id == "freellmapi"
        print("  OK Route filters by capability match")
        
        # Test 4c: Skip unhealthy provider
        health_monitor.mark_unavailable("freellmapi")
        selected = router.route("chat")
        assert selected is not None
        assert selected.provider_id == "llama_cpp"
        print("  OK Route skips unhealthy provider")
        
        # Test 4d: Skip exhausted quota
        health_monitor.mark_healthy("freellmapi")  # restore
        quota_tracker.set_quota_exhausted("freellmapi", usage=999)
        selected = router.route("chat")
        assert selected is not None
        assert selected.provider_id == "llama_cpp"
        print("  OK Route skips exhausted quota provider")
        
        # Test 4e: Returns None when no provider available
        health_monitor.mark_unavailable("llama_cpp")
        selected = router.route("chat")
        assert selected is None
        print("  OK Route returns None when no provider available")
        
        # Test 4f: Fallback selection
        fallback = router.select_fallback(
            excluded_provider_id="freellmapi",
            capability="chat",
        )
        assert fallback is not None
        assert fallback.provider_id == "llama_cpp"
        print("  OK Fallback selection works")
        
        # Test 4g: Get available providers
        available = router.get_available_providers("chat")
        assert len(available) >= 1
        ids = [p.provider_id for p in available]
        assert "freellmapi" in ids
        print("  OK Get available providers works")
        
        results['smart_router'] = True
        print("  OK All smart router tests passed")
    except Exception as e:
        print(f"  FAIL Smart router test: {e}")
        import traceback
        traceback.print_exc()
        results['smart_router'] = False
    
    # Summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    for test_name, passed in results.items():
        status = "PASS" if passed else "FAIL"
        print(f"  {status}: {test_name}")
    
    all_passed = all(results.values())
    print(f"\nOverall: {'ALL TESTS PASSED' if all_passed else 'SOME TESTS FAILED'}")
    print("=" * 70)
    
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(test_all_imports())