"""Retry Controller — Mekanisme retry yang terbatas dan terkontrol.

Modul ini menyediakan logika retry dengan batasan percobaan,
exponential backoff beserta jitter, handling deadline dan timeout,
dan propagasi cancellation. Integrasi dengan error classification
Phase 3A tanpa membuat circular imports.

BERSIH DARI SIDE EFFECTS: Retry controller hanya mengelola
keputusan apakah retry boleh dilakukan; ekseskusi sesungguhnya
diluar tangannya. Tidak melakukan network call, inference, atau
side effect apa pun.
"""

from __future__ import annotations

import random
import time
from typing import Any, Callable, Dict, Optional, Tuple

from security.error_classification import (
    ErrorClassification,
    Retryability,
    FallbackEligibility,
    classify_error,
    is_retryable,
    make_retry_metadata,
)


# ============================================================
# Retry Policy Configuration
# ============================================================

DEFAULT_RETRY_POLICY = {
    "max_attempts": 3,                          # Batas maksimasi percobaan (1 + 2 retry)
    "base_backoff_ms": 1000,                    # Backoff dasar 1 detik
    "max_backoff_ms": 30000,                    # Maksimal 30 detik
    "jitter_percent": 25,                       # ±25% jitter untuk mencegah thundering herd
    "total_time_budget_ms": 60000,              # Budi total waktu 1 menit
    "retryable_error_types": [                  # Error types that can be retried
        "rate_limit",
        "timeout",
        "network_unavailable",
        "provider_unavailable",
    ],
    "non_retryable_error_types": [              # Error types that should NOT be retried
        "authentication_failure",
        "quota_exhausted",
        "invalid_request",
        "ambiguous_execution",
        "user_cancelled",
    ],
}


# ============================================================
# RetryResult — Hasil dari operasi retry
# ============================================================

class RetryResult:
    """Hasil dari operasi retry controller."""

    SUCCESS = "success"
    EXHAUSTED = "exhausted"  # Sudah mencapai max_attempts
    CANCELLED = "cancelled"  # Penghentian karena cancellation
    AMBIGUOUS = "ambiguous"  # Status ambigu - butuh manual review
    NON_RETRYABLE = "non_retryable"  # Error type tidak boleh retry

    def __init__(
        self,
        status: str,
        attempt: int = 0,
        max_attempts: int = 0,
        error_classification: Optional[ErrorClassification] = None,
        error_metadata: Optional[Dict[str, Any]] = None,
        total_elapsed_ms: int = 0,
        cancelled_at_attempt: Optional[int] = None,
    ) -> None:
        self.status = status
        self.attempt = attempt
        self.max_attempts = max_attempts
        self.error_classification = error_classification
        self.error_metadata = error_metadata or {}
        self.total_elapsed_ms = total_elapsed_ms
        self.cancelled_at_attempt = cancelled_at_attempt

    def is_success(self) -> bool:
        return self.status == self.SUCCESS

    def is_exhausted(self) -> bool:
        return self.status == self.EXHAUSTED

    def is_cancelled(self) -> bool:
        return self.status == self.CANCELLED

    def is_ambiguous(self) -> bool:
        return self.status == self.AMBIGUOUS

    def is_non_retryable(self) -> bool:
        return self.status == self.NON_RETRYABLE

    def __repr__(self) -> str:
        return (
            f"RetryResult(status={self.status}, attempt={self.attempt}/"
            f"{self.max_attempts}, elapsed_ms={self.total_elapsed_ms})"
        )


# ============================================================
# Backoff Strategy
# ============================================================

class ExponentialBackoff:
    """Exponential backoff dengan jitter."""

    def __init__(
        self,
        base_ms: int = 1000,
        max_ms: int = 30000,
        jitter_percent: int = 25,
        rng: Optional[random.Random] = None,
    ) -> None:
        self.base_ms = base_ms
        self.max_ms = max_ms
        self.jitter_percent = jitter_percent
        self.rng = rng or random.Random()

    def calculate_delay_ms(self, attempt: int) -> int:
        """Hitung delay untuk percobaan ke-attempt (1-indexed)."""
        # Exponential growth: base * 2^(attempt-1)
        delay_ms = min(self.base_ms * (2 ** (attempt - 1)), self.max_ms)

        # Add jitter: ±jitter_percent of delay_ms
        jitter_ms = int(delay_ms * self.jitter_percent / 100 * self.rng.random())
        delay_ms += jitter_ms if self.rng.random() > 0.5 else -jitter_ms

        # Ensure non-negative and within bounds
        delay_ms = max(0, min(delay_ms, self.max_ms))
        return delay_ms


# ============================================================
# Retry Controller
# ============================================================

class RetryController:
    """
    Controller responsible for determining retry eligibility and
    calculating backoff delays. Does NOT execute the actual retry;

    Args:
        policy: Retry policy dictionary (uses defaults if None)
        clock: Callable returning current time in milliseconds (for testability)
        rng: Optional random.Random instance for jitter (for testability)
    """

    def __init__(
        self,
        policy: Optional[Dict[str, Any]] = None,
        clock: Optional[Callable[[], int]] = None,
        rng: Optional[random.Random] = None,
    ) -> None:
        self.policy = policy or DEFAULT_RETRY_POLICY
        self._clock = clock or (lambda: int(time.time() * 1000))
        self._rng = rng or random.Random()
        # Store retry start time for time budget calculation
        self._retry_start_ms: Optional[int] = None

    def _set_retry_start(self) -> None:
        """Mark the start of a retry sequence for time budget tracking."""
        self._retry_start_ms = self._clock()

    def _get_retry_start_ms(self) -> Optional[int]:
        """Return the stored retry start time, or None if not yet set."""
        return self._retry_start_ms

    def should_retry(
        self,
        error_classification: ErrorClassification,
        error_metadata: Optional[Dict[str, Any]] = None,
        attempt: int = 1,
        cancellation_token: Optional[Any] = None,
    ) -> Tuple[bool, Optional[int]]:
        """
        Determine if a retry should be attempted.

        Returns:
            Tuple of (should_retry: bool, delay_ms: Optional[int])
            - should_retry: True if retry is allowed
            - delay_ms: Delay in milliseconds before next retry (0 if immediate)
        """
        # Automatically set retry start time on first call
        if attempt == 1 and self._retry_start_ms is None:
            self._set_retry_start()

        # 1. Check cancellation first
        if cancellation_token is not None and self._is_cancelled(cancellation_token):
            return False, 0

        # 2. Determine if error is retryable based on its classification
        # Map ErrorClassification to retry policy
        _retryable_classifications = {
            ErrorClassification.RATE_LIMIT,
            ErrorClassification.TIMEOUT,
            ErrorClassification.NETWORK_UNAVAILABLE,
            ErrorClassification.PROVIDER_UNAVAILABLE,
            ErrorClassification.MODEL_ERROR,
        }

        _conditional_classifications = {
            ErrorClassification.QUOTA_EXHAUSTED,
            ErrorClassification.RATE_LIMIT,
            ErrorClassification.NETWORK_UNAVAILABLE,
            ErrorClassification.PROVIDER_UNAVAILABLE,
            ErrorClassification.MODEL_ERROR,
        }

        _non_retryable_classifications = {
            ErrorClassification.AUTHENTICATION_FAILURE,
            ErrorClassification.INVALID_REQUEST,
            ErrorClassification.AMBIGUOUS_EXECUTION,
            ErrorClassification.USER_CANCELLED,
        }

        # Direct check: if classification is explicitly non-retryable, fail closed
        if error_classification in _non_retryable_classifications:
            return False, 0

        # Check if classification is explicitly retryable per policy
        if error_classification in _retryable_classifications:
            pass  # Will proceed to conditional checks below
        else:
            # Unknown or other classification: fail closed
            return False, 0

        # 3. Handle QUOTA_EXHAUSTED might_reset condition
        if error_classification == ErrorClassification.QUOTA_EXHAUSTED:
            might_reset = (
                error_metadata.get("might_reset", False) if error_metadata else False
            )
            if not might_reset:
                return False, 0
            # If might_reset is True, still retry but with cooldown consideration

        # 4. Check maximum attempts
        max_attempts = self.policy["max_attempts"]
        if attempt >= max_attempts:
            return False, 0

        # 5. Check total time budget
        total_budget_ms = self.policy["total_time_budget_ms"]
        elapsed_ms = (
            self._clock() - self._get_retry_start_ms() if self._get_retry_start_ms() else 0
        )
        if elapsed_ms >= total_budget_ms:
            return False, 0

        # 6. Calculate backoff delay
        backoff = ExponentialBackoff(
            base_ms=self.policy["base_backoff_ms"],
            max_ms=self.policy["max_backoff_ms"],
            jitter_percent=self.policy["jitter_percent"],
            rng=self._rng,
        )
        delay_ms = backoff.calculate_delay_ms(attempt)

        # 7. Ensure we don't exceed total budget with this delay
        remaining_budget = total_budget_ms - elapsed_ms
        if delay_ms >= remaining_budget and attempt > 1:
            # Would exceed budget; shorten delay or don't retry
            if remaining_budget > 0:
                delay_ms = max(0, remaining_budget - 10)  # Small buffer
            else:
                return False, 0

        return True, delay_ms

    def _is_cancelled(self, cancellation_token: Any) -> bool:
        """Check if cancellation token indicates cancellation."""
        # Default implementation checks for common cancellation patterns
        if cancellation_token is None:
            return False

        # Check for boolean flag
        if isinstance(cancellation_token, bool):
            return cancellation_token

        # Check for dict with 'cancelled' key
        if isinstance(cancellation_token, dict):
            return cancellation_token.get("cancelled", False)

        # Check for object with .cancelled attribute
        if hasattr(cancellation_token, "cancelled"):
            return getattr(cancellation_token, "cancelled")

        # Default: not cancelled
        return False

    def _get_start_time_ms(self) -> int:
        """Get the start time in milliseconds (for time budget calculation)."""
        # This is a simplified approach; in practice, the controller would
        # store the start time when retry begins
        return self._clock()


# ============================================================
# Execution Wrapper — Safe retry execution with side-effect protection
# ============================================================

class SafeExecutionWrapper:
    """
    Wrapper that executes a callable with retry logic while providing
    idempotency and side-effect protection.

    This is a helper class; the RetryController itself does not execute
    any code. This wrapper ensures that non-idempotent actions are not
    repeated without proper safeguards.
    """

    def __init__(
        self,
        retry_controller: RetryController,
        max_side_effects: int = 1,
    ) -> None:
        self.retry_controller = retry_controller
        self.max_side_effects = max_side_effects
        self.side_effect_count = 0
        self.executed_ids: set = set()  # Track executed request IDs for idempotency

    def execute_with_retry(
        self,
        callable_fn: Callable,
        request_id: str,
        *args,
        error_classifier: Optional[Callable] = None,
        **kwargs,
    ) -> Tuple[Any, RetryResult]:
        """
        Execute a callable with retry, providing idempotency and side-effect protection.

        Args:
            callable_fn: The function to execute
            request_id: Unique identifier for idempotency tracking
            callable_fn: Function to execute with retry
            error_classifier: Optional function to classify errors from exceptions
            args: Positional arguments for the function
            kwargs: Keyword arguments for the function

        Returns:
            Tuple of (result, retry_result)
        """
        attempt = 0
        last_result: Any = None
        last_retry_result: Optional[RetryResult] = None

        while True:
            attempt += 1

            # Check for duplicate execution (idempotency guard)
            # If this request ID was already executed (even if it failed), do not re-execute
            if request_id in self.executed_ids:
                # Duplicate request ID detected - fail closed and require manual review
                # We do not re-execute to avoid repeating non-idempotent side effects
                last_retry_result = RetryResult(
                    status=RetryResult.AMBIGUOUS,
                    attempt=attempt,
                    max_attempts=self.retry_controller.policy["max_attempts"],
                    error_classification=ErrorClassification.AMBIGUOUS_EXECUTION,
                    error_metadata={
                        "reason": "Duplicate request ID detected; not re-executing to prevent "
                        "repeating non-idempotent side effects. Requires manual review.",
                    },
                )
                break

            # Mark this request ID as about to be executed (before callable runs)
            # This ensures duplicate detection works even if the callable raises an exception
            self.executed_ids.add(request_id)

            # Check should retry before executing (for attempt > 1)
            if attempt > 1:
                # Classify the error from the previous attempt
                if error_classifier and last_result is not None:
                    try:
                        error_type = str(type(last_result).__name__).lower()
                        # Try to extract error info from result
                        if hasattr(last_result, "status"):
                            error_type = last_result.status.lower()
                    except Exception:
                        error_type = ""

                    classification, _, _, metadata = classify_error(
                        error_type, {"attempt": attempt}
                    )
                else:
                    # Default: treat unknown as non-retryable
                    classification = ErrorClassification.INTERNAL_ERROR
                    _, _, _, metadata = classify_error("internal_error")

                should_retry, delay_ms = self.retry_controller.should_retry(
                    classification,
                    metadata,
                    attempt=attempt,
                    cancellation_token=kwargs.get("cancellation_token"),
                )

                if not should_retry:
                    # AMBIGUOUS_EXECUTION must never trigger automatic retry
                    if classification in (
                        ErrorClassification.AUTHENTICATION_FAILURE,
                        ErrorClassification.INVALID_REQUEST,
                        ErrorClassification.USER_CANCELLED,
                        ErrorClassification.AMBIGUOUS_EXECUTION,
                    ):
                        last_retry_result = RetryResult(
                            status=RetryResult.NON_RETRYABLE,
                            attempt=attempt,
                            max_attempts=self.retry_controller.policy["max_attempts"],
                            error_classification=classification,
                            error_metadata=metadata,
                        )
                    else:
                        last_retry_result = RetryResult(
                            status=RetryResult.EXHAUSTED,
                            attempt=attempt,
                            max_attempts=self.retry_controller.policy["max_attempts"],
                            error_classification=classification,
                            error_metadata=metadata,
                        )
                    break

            # Execute the callable
            try:
                result = callable_fn(*args, **kwargs)
                last_result = result

                last_retry_result = RetryResult(
                    status=RetryResult.SUCCESS,
                    attempt=attempt,
                    max_attempts=self.retry_controller.policy["max_attempts"],
                )
                break

            except Exception as e:
                last_result = e
                # Classify the error
                classification, _, _, metadata = classify_error(
                    type(e).__name__, {"attempt": attempt, "exception": str(e)}
                )

                should_retry, delay_ms = self.retry_controller.should_retry(
                    classification,
                    metadata,
                    attempt=attempt,
                    cancellation_token=kwargs.get("cancellation_token"),
                )

                if not should_retry:
                    # AMBIGUOUS_EXECUTION must never trigger automatic retry
                    if classification in (
                        ErrorClassification.AUTHENTICATION_FAILURE,
                        ErrorClassification.INVALID_REQUEST,
                        ErrorClassification.USER_CANCELLED,
                        ErrorClassification.AMBIGUOUS_EXECUTION,
                    ):
                        last_retry_result = RetryResult(
                            status=RetryResult.NON_RETRYABLE,
                            attempt=attempt,
                            max_attempts=self.retry_controller.policy["max_attempts"],
                            error_classification=classification,
                            error_metadata=metadata,
                        )
                    else:
                        last_retry_result = RetryResult(
                            status=RetryResult.EXHAUSTED,
                            attempt=attempt,
                            max_attempts=self.retry_controller.policy["max_attempts"],
                            error_classification=classification,
                            error_metadata=metadata,
                        )
                    break

                # Wait before retry with backoff
                if delay_ms and delay_ms > 0:
                    time.sleep(delay_ms / 1000.0)

                # Continue to next iteration

        # Post-execution: check for ambiguous status
        if last_retry_result and last_retry_result.is_ambiguous():
            # Mark for manual review; do not auto-retry
            pass

        return last_result, last_retry_result


# ============================================================
# Convenience Functions
# ============================================================

def create_retry_controller(
    policy: Optional[Dict[str, Any]] = None,
    clock: Optional[Callable[[], int]] = None,
    rng_seed: Optional[int] = None,
) -> RetryController:
    """
    Factory function to create a RetryController with optional seed
    for deterministic jitter in tests.
    """
    rng = random.Random(rng_seed) if rng_seed is not None else None
    return RetryController(policy=policy, clock=clock, rng=rng)


def test_should_retry(
    controller: RetryController,
    error_type: str,
    attempt: int = 1,
    cancellation_token: Optional[Any] = None,
) -> Tuple[bool, Optional[int]]:
    """
    Helper function to test should_retry with a specific error type.
    Returns (should_retry, delay_ms).
    """
    classification, _, _, _ = classify_error(error_type)
    return controller.should_retry(
        classification,
        attempt=attempt,
        cancellation_token=cancellation_token,
    )


# Backward compatibility helper
def legacy_retry(max_attempts: int = 3, base_backoff_ms: int = 1000):
    """
    DEPRECATED: Gunakan RetryController baru.
    Hanya untuk migrasi kode lama.
    """
    from .retry_controller import RetryController, DEFAULT_RETRY_POLICY

    policy = dict(DEFAULT_RETRY_POLICY)
    policy["max_attempts"] = max_attempts
    policy["base_backoff_ms"] = base_backoff_ms
    return RetryController(policy=policy)