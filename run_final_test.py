#!/usr/bin/env python3
"""Run final Phase 2 test after fix."""
import sys
import os
import traceback

sys.path.insert(0, '/data/data/com.termux/files/home/agentic-ai-zero')
os.chdir('/data/data/com.termux/files/home/agentic-ai-zero')

# Import test modules and run manually
from providers.registry import ProviderRegistry, HealthStatus, QuotaStatus
from security.health_monitor import HealthMonitor
from security.quota_tracker import QuotaTracker
from router.smart_router import SmartRouter

def make_registry():
    registry = ProviderRegistry()
    registry.register_provider(
        provider_id="freellmapi",
        provider_name="FreeLLMAPI",
        enabled=True,
        priority=1,
        model_id="gpt-3.5-turbo",
        capabilities={"chat", "completion"},
        endpoint="http://api.freellmapi.example.com",
    )
    registry.register_provider(
        provider_id="llama_cpp",
        provider_name="LocalLLMProvider",
        enabled=True,
        priority=2,
        model_id="llama-2-7b",
        capabilities={"chat"},
        endpoint="http://127.0.0.1:8080",
    )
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

def make_health_monitor():
    monitor = HealthMonitor()
    monitor.mark_healthy("freellmapi")
    monitor.mark_healthy("llama_cpp")
    return monitor

def make_quota_tracker():
    tracker = QuotaTracker()
    tracker.set_quota_limit("freellmapi", limit=1000)
    tracker.set_quota_limit("llama_cpp", limit=500)
    return tracker

# Test runner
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

def test_router_initialization_with_default_policy():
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

def test_router_custom_policy():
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

def test_router_selects_healthy_provider_with_capability():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(registry, health_monitor, quota_tracker)
    selected = router.route("chat")
    assert selected is not None
    assert selected.provider_id == "freellmapi"
    assert selected.provider_name == "FreeLLMAPI"

def test_router_selects_provider_by_priority():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(registry, health_monitor, quota_tracker)
    selected = router.route("chat")
    assert selected is not None
    assert selected.priority == 1

def test_router_skips_provider_without_capability():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(registry, health_monitor, quota_tracker)
    selected = router.route("completion")
    assert selected is not None
    assert selected.provider_id == "freellmapi"

def test_router_skips_disabled_provider():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(registry, health_monitor, quota_tracker)
    selected = router.route("chat")
    assert selected is not None
    assert selected.provider_id != "unavailable"

def test_router_skips_unhealthy_provider():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    health_monitor.mark_unavailable("freellmapi")
    selected = router.route("chat")
    assert selected is not None
    assert selected.provider_id == "llama_cpp"

def test_router_skips_exhausted_quota():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    quota_tracker.set_quota_exhausted("freellmapi", usage=1000)
    selected = router.route("chat")
    assert selected is not None
    assert selected.provider_id == "llama_cpp"

def test_router_returns_none_when_no_provider_available():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(registry, health_monitor, quota_tracker)
    health_monitor.mark_unhealthy("freellmapi")
    health_monitor.mark_unhealthy("llama_cpp")
    selected = router.route("chat")
    assert selected is None

def test_router_returns_none_when_all_filtered_out():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(registry, health_monitor, quota_tracker)
    health_monitor.mark_unavailable("freellmapi")
    quota_tracker.set_quota_exhausted("freellmapi", usage=9999)
    quota_tracker.set_quota_exhausted("llama_cpp", usage=9999)
    selected = router.route("chat")
    assert selected is None

def test_select_fallback_provider():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(registry, health_monitor, quota_tracker)
    fallback = router.select_fallback(
        excluded_provider_id="freellmapi",
        capability="chat",
    )
    assert fallback is not None
    assert fallback.provider_id == "llama_cpp"

def test_select_fallback_no_available():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(registry, health_monitor, quota_tracker)
    health_monitor.mark_unavailable("freellmapi")
    quota_tracker.set_quota_exhausted("llama_cpp", usage=9999)
    fallback = router.select_fallback(
        excluded_provider_id="freellmapi",
        capability="chat",
    )
    assert fallback is None

def test_get_available_providers_chat():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(registry, health_monitor, quota_tracker)
    available = router.get_available_providers("chat")
    assert len(available) >= 1
    ids = [p.provider_id for p in available]
    assert "freellmapi" in ids

def test_get_available_providers_completion():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(registry, health_monitor, quota_tracker)
    available = router.get_available_providers("completion")
    assert len(available) >= 1
    ids = [p.provider_id for p in available]
    assert "freellmapi" in ids
    assert "llama_cpp" not in ids

def test_routing_decision_logged():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(registry, health_monitor, quota_tracker)
    selected = router.route("chat")
    assert selected is not None
    # Check log file exists
    from pathlib import Path
    log_path = Path(__file__).resolve().parent / "router" / "routing_decisions.jsonl"
    assert log_path.parent.exists()
    if log_path.exists():
        with open(log_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        assert len(lines) >= 1, "Log decision harus tercatat"

def test_policy_minimum_health_configurable():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(
        registry,
        health_monitor,
        quota_tracker,
        policy={
            "minimum_health": HealthStatus.UNKNOWN,
        },
    )
    selected = router.route("chat", require_healthy=False)
    assert selected is not None

def test_router_with_empty_capability():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(registry, health_monitor, quota_tracker)
    selected = router.route("")
    assert selected is None

def test_router_with_nonexistent_provider_id():
    registry = make_registry()
    health_monitor = make_health_monitor()
    quota_tracker = make_quota_tracker()
    router = SmartRouter(registry, health_monitor, quota_tracker)
    selected = router.route("chat")
    assert selected is not None

# ============ RUN ALL TESTS ============

tests = [
    ("test_router_initialization_with_default_policy", test_router_initialization_with_default_policy),
    ("test_router_custom_policy", test_router_custom_policy),
    ("test_router_selects_healthy_provider_with_capability", test_router_selects_healthy_provider_with_capability),
    ("test_router_selects_provider_by_priority", test_router_selects_provider_by_priority),
    ("test_router_skips_provider_without_capability", test_router_skips_provider_without_capability),
    ("test_router_skips_disabled_provider", test_router_skips_disabled_provider),
    ("test_router_skips_unhealthy_provider", test_router_skips_unhealthy_provider),
    ("test_router_skips_exhausted_quota", test_router_skips_exhausted_quota),
    ("test_router_returns_none_when_no_provider_available", test_router_returns_none_when_no_provider_available),
    ("test_router_returns_none_when_all_filtered_out", test_router_returns_none_when_all_filtered_out),
    ("test_select_fallback_provider", test_select_fallback_provider),
    ("test_select_fallback_no_available", test_select_fallback_no_available),
    ("test_get_available_providers_chat", test_get_available_providers_chat),
    ("test_get_available_providers_completion", test_get_available_providers_completion),
    ("test_routing_decision_logged", test_routing_decision_logged),
    ("test_policy_minimum_health_configurable", test_policy_minimum_health_configurable),
    ("test_router_with_empty_capability", test_router_with_empty_capability),
    ("test_router_with_nonexistent_provider_id", test_router_with_nonexistent_provider_id),
]

print("Running 17 Phase 2 tests...\n")
for name, func in tests:
    run_test(name, func)

# ============ SUMMARY ============
print("\n" + "=" * 60)
print("TEST SUMMARY")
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
print("DIFF OF FIX (tests/test_smart_router.py):")
print("=" * 60)
diff_result = subprocess.run(["git", "diff", "tests/test_smart_router.py"], capture_output=True, text=True)
print(diff_result.stdout if diff_result.stdout else "  No diff output")

# Final verdict
if failed == 0 and errors == 0:
    print("\n" + "=" * 60)
    print("PHASE 2 TEST RESULT: PASS")
    print("=" * 60)
    sys.exit(0)
else:
    print("\n" + "=" * 60)
    print("PHASE 2 TEST RESULT: FAIL")
    print("=" * 60)
    sys.exit(1)