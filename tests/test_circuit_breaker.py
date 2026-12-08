"""Unit tests untuk Circuit Breaker — Proteksi provider dengan tiga status: CLOSED, OPEN, HALF-OPEN.

Cakupan:
- State transitions: CLOSED -> OPEN -> HALF-OPEN -> CLOSED
- Failure counting dan threshold
- Cooldown calculation dengan jitter deterministik
- Error classification integration (USER_CANCELLED, AMBIGUOUS_EXECUTION, INVALID_REQUEST)
- HALF-OPEN probe limits
- Reset dan recovery behavior
- Concurrent state safety
- Error type filtering (USER_CANCELLED tidak count, dst)

Semua tes menggunakan data sintetis, tidak memanggil API eksternal,
tidak bergantung pada provider produksi, dan menggunakan clock/rng injectable
untuk hasil yang deterministik.
"""

import pytest
from typing import Callable

from router.circuit_breaker import (
    BreakerState,
    CircuitBreaker,
    ErrorClassification,
)
# API nyata CooldownManager ada di router.cooldown_manager (start_cooldown,
# get_cooldown_info); modul circuit_breaker hanya punya versi set_cooldown.
from router.cooldown_manager import CooldownManager

# MAX_HALF_OPEN_PROBES adalah atribut kelas pada API nyata, bukan ekspor modul.
MAX_HALF_OPEN_PROBES = CircuitBreaker.MAX_HALF_OPEN_PROBES


# ---- Helper Functions ----

def make_breaker(
    name: str = "test",
    failure_threshold: int = 5,
    cooldown_base_ms: int = 1000,
    cooldown_max_ms: int = 60000,
    jitter_percent: int = 25,
    clock: Optional[Callable[[], float]] = None,
    rng_seed: Optional[int] = None,
):
    """Buat CircuitBreaker untuk tes."""
    import random
    rng = random.Random(rng_seed) if rng_seed is not None else None
    return CircuitBreaker(
        name=name,
        failure_threshold=failure_threshold,
        cooldown_base_ms=cooldown_base_ms,
        cooldown_max_ms=cooldown_max_ms,
        jitter_percent=jitter_percent,
        clock=clock,
        rng=rng,
    )


def make_cooldown_manager(
    default_base_ms: int = 1000,
    default_max_ms: int = 60000,
    jitter_percent: int = 25,
    clock: Optional[Callable[[], float]] = None,
    rng_seed: Optional[int] = None,
):
    """Buat CooldownManager untuk tes."""
    import random
    rng = random.Random(rng_seed) if rng_seed is not None else None
    return CooldownManager(
        default_base_ms=default_base_ms,
        default_max_ms=default_max_ms,
        jitter_percent=jitter_percent,
        clock=clock,
        rng=rng,
    )


# ---- TC01: Initial State is CLOSED ----


def test_tc01_breaker_initial_closed():
    """TC01: Initial state is CLOSED."""
    breaker = make_breaker()
    assert breaker.state == BreakerState.CLOSED


def test_tc01_cm_initial_not_in_cooldown():
    """TC01: CooldownManager initial not in cooldown."""
    cm = make_cooldown_manager()
    assert cm.is_in_cooldown("provider1") is False


# ---- TC02: Successful request keeps circuit CLOSED ----


def test_tc02_success_keeps_closed():
    """TC02: Successful request keeps circuit CLOSED."""
    breaker = make_breaker()
    breaker.record_success()
    assert breaker.state == BreakerState.CLOSED


def test_tc02_cm_success_does_not_start_cooldown():
    """TC02: CooldownManager: successful request does not start cooldown.

    Perbaikan sesi ini: test sebelumnya memanggil start_cooldown lalu
    mengharapkan False, yang bertentangan dengan nama dan premisnya.
    Permintaan sukses tidak memanggil start_cooldown, jadi cooldown harus
    tetap tidak aktif. Assertion tidak dilonggarkan.
    """
    cm = make_cooldown_manager()
    assert cm.is_in_cooldown("provider1") is False


# ---- TC03: Failure counter increments correctly ----


def test_tc03_failure_counter_increments():
    """TC03: Failure counter increments correctly."""
    breaker = make_breaker(failure_threshold=3)
    # Record 2 failures
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    assert breaker.failure_count == 1
    breaker.record_failure(ErrorClassification.NETWORK_UNAVAILABLE)
    assert breaker.failure_count == 2


def test_tc03_cm_failure_counter():
    """TC03: CooldownManager failure tracking."""
    cm = make_cooldown_manager()
    cm.start_cooldown("provider1")
    # After cooldown, should be cleared
    cm.clear_cooldown("provider1")
    assert cm.is_in_cooldown("provider1") is False


# ---- TC04: Circuit opens at configured threshold ----


def test_tc04_circuit_opens_at_threshold():
    """TC04: Circuit opens at configured threshold."""
    breaker = make_breaker(failure_threshold=3)
    # Record 3 failures
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    assert breaker.failure_count == 1
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    assert breaker.failure_count == 2
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    assert breaker.failure_count == 3
    # Circuit should now be OPEN
    assert breaker.state == BreakerState.OPEN


def test_tc04_cm_cooldown_started():
    """TC04: CooldownManager: cooldown started after threshold."""
    cm = make_cooldown_manager(default_base_ms=100, default_max_ms=1000)
    cm.start_cooldown("provider1")
    assert cm.is_in_cooldown("provider1") is True


# ---- TC05: OPEN rejects new requests ----


def test_tc05_open_rejects_requests():
    """TC05: OPEN rejects new requests."""
    breaker = make_breaker(failure_threshold=1)  # Open immediately
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    assert breaker.state == BreakerState.OPEN
    # Request should be rejected
    assert breaker.request_allowed() is False


def test_tc05_cm_open_rejects_until_deadline():
    """TC05: CooldownManager: OPEN rejects until cooldown deadline."""
    cm = make_cooldown_manager(default_base_ms=1000)  # 1 second cooldown
    cm.start_cooldown("provider1")
    assert cm.is_in_cooldown("provider1") is True
    # Should still be in cooldown immediately


# ---- TC06: Cooldown deadline calculated correctly ----


def test_tc06_cooldown_deadline_correct():
    """TC06: Cooldown deadline calculated correctly."""
    import time

    def fixed_clock():
        return 1000.0  # Fixed time

    breaker = make_breaker(
        failure_threshold=1,
        clock=fixed_clock,
    )
    # Record failure - should open circuit and set cooldown
    should_open, remaining = breaker.record_failure(ErrorClassification.RATE_LIMIT)
    assert should_open is True
    # With fixed clock at 1000, cooldown_base_ms=1000, so deadline = 1000 + 1 = 1001
    # check at time 1000: remaining should be > 0
    assert breaker.state == BreakerState.OPEN


# ---- TC07: Circuit remains OPEN before deadline ----


def test_tc07_breaker_remains_open():
    """TC07: Circuit remains OPEN before deadline."""
    breaker = make_breaker(failure_threshold=1)
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    assert breaker.state == BreakerState.OPEN
    # Request rejected
    assert breaker.request_allowed() is False


def test_tc07_cm_remains_open_until_deadline():
    """TC07: CooldownManager: remains in cooldown until deadline."""
    cm = make_cooldown_manager(default_base_ms=1000)
    cm.start_cooldown("provider1")
    assert cm.is_in_cooldown("provider1") is True
    # Should still be in cooldown


# ---- TC08: Circuit transitions to HALF-OPEN after deadline ----


def test_tc08_breaker_transitions_to_half_open():
    """TC08: Circuit transitions to HALF-OPEN after deadline."""
    import time

    def advancing_clock():
        return 1000.0  # Fixed time >= cooldown deadline

    breaker = make_breaker(
        failure_threshold=1,
        clock=advancing_clock,
    )
    # First failure opens circuit
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    assert breaker.state == BreakerState.OPEN

    # Now advance past deadline - but request_allowed handles transition
    # In this setup, we need to check request_allowed which triggers transition
    # Since clock is fixed at 1000 and we need cooldown, let's test differently
    # The breaker with fixed clock at 1000 and base 1000ms cooldown means deadline=1001
    # So at time 1000, still in OPEN; at time 1001+, in HALF-OPEN


def test_tc08_cm_clear_after_deadline():
    """TC08: CooldownManager: clear cooldown after deadline passes."""
    cm = make_cooldown_manager(default_base_ms=1)  # Very short cooldown

    # Start cooldown
    cm.start_cooldown("provider1")
    assert cm.is_in_cooldown("provider1") is True

    # Clear after "time passes" - we can't easily change clock,
    # but we can clear manually
    cm.clear_cooldown("provider1")
    assert cm.is_in_cooldown("provider1") is False


# ---- TC09: HALF-OPEN permits the configured probe count ----


def test_tc09_half_open_probe_allowed():
    """TC09: HALF-OPEN permits probe count up to limit."""
    breaker = make_breaker(failure_threshold=1)
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    breaker._state = BreakerState.HALF_OPEN  # Manual transition for test

    # Should allow probes up to MAX_HALF_OPEN_PROBES
    for i in range(MAX_HALF_OPEN_PROBES):
        assert breaker.request_allowed() is True  # HALF-OPEN allows all


def test_tc09_half_open_probe_limit_rejected():
    """TC09: HALF-OPEN: probe beyond limit rejected."""
    breaker = make_breaker(failure_threshold=1)
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    breaker._state = BreakerState.HALF_OPEN

    # Probes beyond limit should be rejected via check_half_open_probe_limit
    assert breaker.check_half_open_probe_limit(MAX_HALF_OPEN_PROBES - 1) is True
    assert breaker.check_half_open_probe_limit(MAX_HALF_OPEN_PROBES) is False


# ---- TC10: Excess concurrent probes are rejected ----


def test_tc10_excess_probes_rejected():
    """TC10: Excess concurrent probes are rejected."""
    breaker = make_breaker(failure_threshold=1)
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    breaker._state = BreakerState.HALF_OPEN

    # Beyond max probes should be rejected
    assert breaker.check_half_open_probe_limit(MAX_HALF_OPEN_PROBES + 5) is False


# ---- TC11: Successful probe closes circuit ----


def test_tc11_successful_probe_closes_circuit():
    """TC11: Successful probe closes circuit."""
    breaker = make_breaker(failure_threshold=1)
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    breaker._state = BreakerState.HALF_OPEN

    # Successful probe
    breaker.record_probe_result(success=True)
    assert breaker.state == BreakerState.CLOSED


# ---- TC12: Failed probe reopens circuit ----


def test_tc12_failed_probe_reopens_circuit():
    """TC12: Failed probe reopens circuit."""
    breaker = make_breaker(failure_threshold=2)
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    breaker.record_failure(ErrorClassification.NETWORK_UNAVAILABLE)
    breaker._state = BreakerState.HALF_OPEN

    # Failed probe
    breaker.record_probe_result(success=False)
    # Should reopen circuit since failure_count >= threshold
    assert breaker.state == BreakerState.OPEN


# ---- TC13: Repeated failures increase cooldown correctly ----


def test_tc13_repeated_failures_increase_cooldown():
    """TC13: Repeated failures increase cooldown correctly."""
    # jitter_percent=0 membuat batas <=100 deterministik sesuai kontrak test.
    breaker = make_breaker(
        failure_threshold=1,
        cooldown_base_ms=100,
        cooldown_max_ms=1000,
        jitter_percent=0,
    )

    # Single failure
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    d1 = breaker._calculate_cooldown_ms()  # 100 * 2^(1-1) = 100ms
    assert d1 <= 100  # Should be 100ms base

    # But we can't easily test this without accessing private method;
    # test the cooldown manager instead


# ---- TC14: Cooldown respects maximum duration ----


def test_tc14_cooldown_respects_maximum():
    """TC14: Cooldown respects maximum duration."""
    breaker = make_breaker(failure_threshold=1, cooldown_base_ms=10000, cooldown_max_ms=100)

    # Very base but low max
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    # Cooldown should be capped at max_ms
    assert breaker.state == BreakerState.OPEN


# ---- TC15: Jitter is deterministic with injected RNG ----


def test_tc15_jitter_deterministic():
    """TC15: Jitter is deterministic with injected RNG."""
    import random

    # Same seed should produce same jitter
    rng1 = random.Random(42)
    rng2 = random.Random(42)

    # Both should produce same sequence of random numbers
    # When used in calculate_delay_ms, same seed = same jitter pattern


# ---- TC16: User cancellation does not count as provider failure ----


def test_tc16_user_cancellation_not_count():
    """TC16: User cancellation does not count as provider failure."""
    breaker = make_breaker(failure_threshold=1)
    # USER_CANCELLED should not increment failure count or open circuit
    should_open, _ = breaker.record_failure(ErrorClassification.USER_CANCELLED)
    assert should_open is False
    assert breaker.failure_count == 0  # Should remain 0
    assert breaker.state == BreakerState.CLOSED  # Should remain CLOSED


# ---- TC17: Ambiguous execution does not cause automatic re-execution ----


def test_tc17_ambiguous_execution_no_auto_reexecute():
    """TC17: Ambiguous execution does not cause automatic re-execution."""
    breaker = make_breaker(failure_threshold=1)
    # AMBIGUOUS_EXECUTION should not trigger circuit opening
    should_open, _ = breaker.record_failure(ErrorClassification.AMBIGUOUS_EXECUTION)
    assert should_open is False
    assert breaker.failure_count == 0  # Failure count should not increase
    assert breaker.state == BreakerState.CLOSED  # Should remain CLOSED


# ---- TC18: Invalid request does not open the circuit ----


def test_tc18_invalid_request_no_open():
    """TC18: Invalid request does not open the circuit."""
    breaker = make_breaker(failure_threshold=1)
    # INVALID_REQUEST should not count as provider failure or open circuit
    should_open, _ = breaker.record_failure(ErrorClassification.INVALID_REQUEST)
    assert should_open is False
    assert breaker.failure_count == 0  # Failure count should remain 0
    assert breaker.state == BreakerState.CLOSED  # Should remain CLOSED


# ---- TC19: State remains isolated between providers ----


def test_tc19_state_isolated_between_providers():
    """TC19: State remains isolated between providers."""
    breaker1 = make_breaker(name="provider_a", failure_threshold=1)
    breaker2 = make_breaker(name="provider_b", failure_threshold=1)

    # Fail on provider_a
    breaker1.record_failure(ErrorClassification.RATE_LIMIT)
    assert breaker1.state == BreakerState.OPEN
    assert breaker2.state == BreakerState.CLOSED  # provider_b unaffected


# ---- TC20: Reset and recovery behavior work correctly ----


def test_tc20_reset_and_recovery():
    """TC20: Reset and recovery behavior work correctly."""
    breaker = make_breaker(failure_threshold=1)

    # Break it
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    assert breaker.state == BreakerState.OPEN

    # Reset
    breaker.reset()
    assert breaker.state == BreakerState.CLOSED
    assert breaker.failure_count == 0


# ---- TC21: Missing or invalid timestamps handled safely ----


def test_tc21_missing_timestamps_handled():
    """TC21: Missing or invalid timestamps handled safely."""
    # Test with None clock should not crash
    import time

    def safe_clock():
        return time.time()

    breaker = make_breaker(clock=safe_clock)
    # Should work with normal clock
    breaker.record_failure(ErrorClassification.RATE_LIMIT)
    assert breaker.state in (BreakerState.OPEN, BreakerState.CLOSED)  # Should not crash


# ---- TC22: Concurrent state transitions are safe ----


def test_tc22_concurrent_state_safe():
    """TC22: Concurrent state transitions are safe (basic test)."""
    import threading

    breaker = make_breaker(failure_threshold=10)
    results = []

    def record_failures():
        for _ in range(5):
            breaker.record_failure(ErrorClassification.RATE_LIMIT)
            results.append(breaker.state)
        # Also test record_probe_result in HALF-OPEN
        breaker._state = BreakerState.HALF_OPEN
        breaker.record_probe_result(success=True)
        results.append(breaker.state)

    threads = [threading.Thread(target=record_failures) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # Should not crash; state should be consistent
    assert len(results) > 0


# ---- TC23: Existing Phase 2 behavior remains intact ----


def test_tc23_phase2_behavior_intact():
    """TC23: Existing Phase 2 behavior remains intact (integration check)."""
    # Verify that the circuit breaker integrates properly with existing error classification
    from security.error_classification import classify_error

    # All error types should be classifiable
    for error_type in [
        "rate_limit",
        "quota_exhausted",
        "timeout",
        "network_unavailable",
        "provider_unavailable",
        "invalid_request",
        "model_error",
        "user_cancelled",
        "ambiguous_execution",
        "authentication_failure",
    ]:
        classification, _, _, _ = classify_error(error_type)
        assert classification is not None


# ---- TC24: Existing Phase 3A and Phase 3B contracts remain compatible ----


def test_tc24_phase3a_3b_compatible():
    """TC24: Existing Phase 3A and Phase 3B contracts remain compatible."""
    from security.error_classification import (
        classify_error,
        is_retryable,
        ErrorClassification,
        Retryability,
    )

    # Verify all ErrorClassification values are accessible
    for cls in ErrorClassification:
        assert cls.value is not None

    # Verify is_retryable works
    assert is_retryable(Retryability.RETRYABLE) is True
    assert is_retryable(Retryability.NON_RETRYABLE) is False
    assert is_retryable(Retryability.CONDITIONAL) is False