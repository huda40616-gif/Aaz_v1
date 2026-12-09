"""Regresi terbatas: pemetaan literal 'authentication_failure'.

Test ini hanya memeriksa pemetaan yang disetujui owner. Tidak mengubah
assertion test lain dan tidak menyentuh area lain dari classifier.
"""

from security.error_classification import (
    ErrorClassification,
    classify_from_exception,
    legacy_classify,
)


class AuthenticationError(Exception):
    """Exception sintetis dengan nama yang sudah ada di exception_map."""


def test_legacy_classify_authentication_failure():
    assert legacy_classify("authentication_failure") == "authentication_failure"


def test_legacy_classify_rate_limit_tidak_berubah():
    assert legacy_classify("rate_limit") == "rate_limit"


def test_classify_from_exception_authentication_error():
    classification, _, _, _ = classify_from_exception(AuthenticationError("x"))
    assert classification == ErrorClassification.AUTHENTICATION_FAILURE
