"""Regresi untuk deadlock CircuitBreaker dan clock RetryController.

Test ini sengaja dibuat tanpa sleep nyata dan tanpa jaringan. Thread deadlock
dibuat daemon agar proses pytest tetap bisa keluar saat test gagal.
"""

import threading

from router.circuit_breaker import BreakerState, CircuitBreaker
from router.retry_controller import RetryController
from security.error_classification import ErrorClassification


def test_record_failure_completes_without_deadlock():
    breaker = CircuitBreaker(name="regresi", failure_threshold=1)
    finished = threading.Event()
    outcome = {}

    def worker():
        try:
            outcome["value"] = breaker.record_failure(
                ErrorClassification.RATE_LIMIT
            )
        finally:
            finished.set()

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()

    assert finished.wait(2.0), "record_failure deadlock (tidak selesai dalam 2 detik)"
    assert outcome["value"][0] is True
    assert breaker.state == BreakerState.OPEN


def test_retry_controller_default_clock_is_callable():
    controller = RetryController()
    assert callable(controller._clock)
    should_retry, delay_ms = controller.should_retry(
        ErrorClassification.TIMEOUT, attempt=1
    )
    assert should_retry is True
    assert delay_ms > 0
