"""Error Classification — Klasifikasi kegagalan yang konsisten untuk Phase 3.

Modul ini menyediakan enum error type, klasifikasi retryability,
dan metadata failure untuk seluruh komponen reliability Phase 3.
Tidak bergantung pada API eksternal; hanya menggunakan synthetic data.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional, Tuple


class ErrorClassification(Enum):
    """Klasifikasi error yang konsisten untuk seluruh sistem."""

    AUTHENTICATION_FAILURE = "authentication_failure"
    RATE_LIMIT = "rate_limit"
    QUOTA_EXHAUSTED = "quota_exhausted"
    TIMEOUT = "timeout"
    NETWORK_UNAVAILABLE = "network_unavailable"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    INVALID_REQUEST = "invalid_request"
    MODEL_ERROR = "model_error"
    USER_CANCELLED = "user_cancelled"
    AMBIGUOUS_EXECUTION = "ambiguous_execution"
    INTERNAL_ERROR = "internal_error"


class Retryability(Enum):
    """Klasifikasi apakah error boleh di-retry."""

    RETRYABLE = "retryable"
    NON_RETRYABLE = "non_retryable"
    CONDITIONAL = "conditional"  # Retry depend pada kondisi tambahan


class FallbackEligibility(Enum):
    """Klasifikasi apakah error memungkinkan fallback."""

    ELIGIBLE = "eligible"
    INELIGIBLE = "ineligible"
    CONDITIONAL = "conditional"


# Error metadata schema
ErrorMetadata = Dict[str, Any]


def classify_error(
    error_type: str,
    error_detail: Optional[Dict[str, Any]] = None,
    provider_status: Optional[Any] = None,
) -> Tuple[ErrorClassification, Retryability, FallbackEligibility, ErrorMetadata]:
    """
    Klasifikasi error ke kategori standar dengan retryability dan fallback eligibility.

    Args:
        error_type: Tipe error sebagai string (misalnya "rate_limit", "timeout")
        error_detail: Detail tambahan tentang error (optional)
        provider_status: Status provider terkait (optional)

    Returns:
        Tuple of (ErrorClassification, Retryability, FallbackEligibility, ErrorMetadata)
    """
    metadata: ErrorMetadata = {
        "error_type_raw": error_type,
        "timestamp": error_detail.get("timestamp") if error_detail else None,
        "retryable": None,
        "fallback_eligible": None,
        "user_cancelled": False,
        "ambiguous": False,
    }

    # Normalisasi error type
    error_lower = error_type.lower().replace(" ", "_").replace("-", "_")

    # CLASSIFICATION LOGIC
    if error_lower in (
        "auth",
        "auth_failure",
        "authentication_failure",
        "invalid_key",
        "bad_credentials",
        "unauthorized",
    ):
        classification = ErrorClassification.AUTHENTICATION_FAILURE
        retryability = Retryability.NON_RETRYABLE
        fallback_eligibility = FallbackEligibility.INELIGIBLE
        metadata.update(
            {
                "retryable": False,
                "fallback_eligible": False,
                "user_cancelled": False,
                "ambiguous": False,
                "reason": "Kredensial tidak valid; harus diperbaikan manualmente.",
            }
        )

    elif error_lower in ("rate_limit", "rl", "too_many_requests"):
        classification = ErrorClassification.RATE_LIMIT
        retryability = Retryability.CONDITIONAL
        fallback_eligibility = FallbackEligibility.ELIGIBLE
        metadata.update(
            {
                "retryable": True,
                "fallback_eligible": True,
                "user_cancelled": False,
                "ambiguous": False,
                "reason": "Terlalu banyak request; retry dengan backoff eksponensial.",
                "cooldown_seconds": 30,
            }
        )

    elif error_lower in ("quota_exhausted", "quota_empty", "usage_limit"):
        classification = ErrorClassification.QUOTA_EXHAUSTED
        retryability = Retryability.CONDITIONAL
        fallback_eligibility = FallbackEligibility.CONDITIONAL
        metadata.update(
            {
                "retryable": True,
                "fallback_eligible": False,
                "user_cancelled": False,
                "ambiguous": False,
                "reason": "Kuota habis; retry hanya jika quota mungkin reset (misalnya siklus bulanan).",
                "cooldown_seconds": 120,
                "might_reset": error_detail.get("might_reset", False) if error_detail else False,
            }
        )

    elif error_lower in ("timeout", "time_out", "no_response"):
        classification = ErrorClassification.TIMEOUT
        retryability = Retryability.RETRYABLE
        fallback_eligibility = FallbackEligibility.ELIGIBLE
        metadata.update(
            {
                "retryable": True,
                "fallback_eligible": True,
                "user_cancelled": False,
                "ambiguous": False,
                "reason": "Provider tidak merespons dalam waktu yang ditentukan; retry dengan backoff.",
                "cooldown_seconds": 15,
            }
        )

    elif error_lower in (
        "network_unavailable",
        "no_network",
        "connection_error",
        "dns_failure",
        "offline",
    ):
        classification = ErrorClassification.NETWORK_UNAVAILABLE
        retryability = Retryability.CONDITIONAL
        fallback_eligibility = FallbackEligibility.ELIGIBLE
        metadata.update(
            {
                "retryable": True,
                "fallback_eligible": True,
                "user_cancelled": False,
                "ambiguous": False,
                "reason": "Jaringan tidak tersedia; retry ketika kembali online.",
                "cooldown_seconds": 30,
            }
        )

    elif error_lower in ("provider_unavailable", "provider_down", "offline_provider"):
        classification = ErrorClassification.PROVIDER_UNAVAILABLE
        retryability = Retryability.CONDITIONAL
        fallback_eligibility = FallbackEligibility.ELIGIBLE
        metadata.update(
            {
                "retryable": True,
                "fallback_eligible": True,
                "user_cancelled": False,
                "ambiguous": False,
                "reason": "Provider tidak tersedia (health UNAVAILABLE); retry setelah pulih.",
                "cooldown_seconds": 30,
            }
        )

    elif error_lower in ("invalid_request", "bad_request", "malformed_request", "wrong_capability"):
        classification = ErrorClassification.INVALID_REQUEST
        retryability = Retryability.NON_RETRYABLE
        fallback_eligibility = FallbackEligibility.INELIGIBLE
        metadata.update(
            {
                "retryable": False,
                "fallback_eligible": False,
                "user_cancelled": False,
                "ambiguous": False,
                "reason": "Request tidak valid (salah bentuk); tidak boleh retry tanpa memperbaiki request.",
            }
        )

    elif error_lower in ("model_error", "model_failure", "generation_error"):
        classification = ErrorClassification.MODEL_ERROR
        retryability = Retryability.CONDITIONAL
        fallback_eligibility = FallbackEligibility.CONDITIONAL
        metadata.update(
            {
                "retryable": True,
                "fallback_eligible": True,
                "user_cancelled": False,
                "ambiguous": False,
                "reason": "Error model; retry depend pada jenis error. Bisa ditingkatkan ke local fallback.",
                "cooldown_seconds": 30,
            }
        )

    elif error_lower in ("user_cancelled", "cancellation", "cancel", "user_stopped"):
        classification = ErrorClassification.USER_CANCELLED
        retryability = Retryability.NON_RETRYABLE
        fallback_eligibility = FallbackEligibility.INELIGIBLE
        metadata.update(
            {
                "retryable": False,
                "fallback_eligible": False,
                "user_cancelled": True,
                "ambiguous": False,
                "reason": "Dibatalkan oleh pengguna; hentikan propagasi eksekusi.",
            }
        )

    elif error_lower in ("ambiguous", "uncertain", "unknown_state", "ambiguous_execution"):
        classification = ErrorClassification.AMBIGUOUS_EXECUTION
        retryability = Retryability.NON_RETRYABLE
        fallback_eligibility = FallbackEligibility.INELIGIBLE
        metadata.update(
            {
                "retryable": False,
                "fallback_eligible": False,
                "user_cancelled": False,
                "ambiguous": True,
                "reason": "Status eksekusi ambigu - butuh pemeriksaan manual. Jangan retry otomatis atau ulang side effect.",
            }
        )

    else:
        # Default ke INTERNAL_ERROR untuk error yang tidak dikenali
        classification = ErrorClassification.INTERNAL_ERROR
        retryability = Retryability.NON_RETRYABLE
        fallback_eligibility = FallbackEligibility.INELIGIBLE
        metadata.update(
            {
                "retryable": False,
                "fallback_eligible": False,
                "user_cancelled": False,
                "ambiguous": False,
                "reason": f"Error tidak diketahui: {error_type}. Butuh review manual.",
            }
        )

    metadata["retryable"] = retryability.value
    metadata["fallback_eligible"] = fallback_eligibility.value

    return classification, retryability, fallback_eligibility, metadata


def is_retryable(retryability: Retryability) -> bool:
    """Cek apakah classified error boleh di-retry."""
    return retryability == Retryability.RETRYABLE


is_non_retryable = lambda r: r != Retryability.RETRYABLE


def is_fallback_eligible(fallback_eligibility: FallbackEligibility) -> bool:
    """Cek apakah classified error memungkinkan fallback."""
    return fallback_eligibility == FallbackEligibility.ELIGIBLE


def classify_from_exception(
    exception: Exception,
    provider_status: Optional[Any] = None,
) -> Tuple[ErrorClassification, Retryability, FallbackEligibility, ErrorMetadata]:
    """
    Klasifikasi error dari exception object.

    Args:
        exception: Exception object dari kesalahan executor
        provider_status: Status provider terkait (opsional)

    Returns:
        Tuple of (ErrorClassification, Retryability, FallbackEligibility, ErrorMetadata)
    """
    error_type = type(exception).__name__

    # Map exception names to error types
    exception_map = {
        "AuthenticationError": "authentication_failure",
        "RateLimitError": "rate_limit",
        "TimeoutError": "timeout",
        "ConnectionError": "network_unavailable",
        "ProviderError": "provider_unavailable",
        "ValueError": "invalid_request",
        "ModelError": "model_error",
    }

    normalized = exception_map.get(error_type)
    if normalized:
        return classify_error(normalized, provider_status=provider_status)

    # Jika exception tidak dipetakan, cek pesan exception
    msg = (exception.args[0] if exception.args else "").lower()
    return classify_error(msg, provider_status=provider_status)


# Convenience functions for common patterns
def make_failure_metadata(
    error_type: str,
    *,
    timestamp: Optional[float] = None,
    provider_id: Optional[str] = None,
    quota_limit: Optional[int] = None,
    quota_usage: Optional[int] = None,
    **kwargs: Any,
) -> ErrorMetadata:
    """Buat metadata kegagalan dengan field standar."""
    metadata: ErrorMetadata = {
        "error_type": error_type,
        "timestamp": timestamp,
        "provider_id": provider_id,
        "quota_limit": quota_limit,
        "quota_usage": quota_usage,
    }
    metadata.update(kwargs)
    return metadata


def make_retry_metadata(
    *,
    error_classification: ErrorClassification,
    retry_count: int = 0,
    max_attempts: int = 3,
    base_backoff_ms: int = 1000,
    total_elapsed_ms: int = 0,
    **kwargs: Any,
) -> ErrorMetadata:
    """Buat metadata retry dengan field standar."""
    metadata: ErrorMetadata = {
        "error_classification": error_classification.value,
        "retry_count": retry_count,
        "max_attempts": max_attempts,
        "base_backoff_ms": base_backoff_ms,
        "total_elapsed_ms": total_elapsed_ms,
    }
    metadata.update(kwargs)
    return metadata


# Backward compatibility helper
def legacy_classify(error_type: str) -> str:
    """
    DEPRECATED: Gunakan classify_error() baru.
    Hanya untuk migrasi kode lama yang masih menggunakan string sederhana.
    """
    classification, _, _, _ = classify_error(error_type)
    return classification.value