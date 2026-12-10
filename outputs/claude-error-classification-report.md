# Laporan Perubahan Terbatas — Pemetaan `authentication_failure`

Tanggal: 2026-12-03  
Lingkungan: Termux, Python 3.14, pytest 9.2.0  
Proyek: `~/agentic-ai-zero`  
Backup: `~/backup-json-schema/sesi-error-classification/error_classification.py`

## Keputusan owner yang dikutip

> "security/error_classification.py: IZIN (hanya tambah pemetaan "authentication_failure" -> AUTHENTICATION_FAILURE, plus test regresi; assertion test retry tidak diubah)."

Tidak ada penafsiran lebih luas. Yang diubah hanya satu entri literal di `security/error_classification.py` dan satu file test regresi baru. Tidak ada assertion di `tests/test_retry_controller.py` atau test lain yang disentuh.

**Tidak termasuk tahap ini:** `AMBIGUOUS_EXECUTION`, `router/*`, `agents/*`, `runtime/*`, `providers/*`, `PolicyEngine`, `DecisionParser`, llama-server/G3/G4, `resume()`, tool nyata, jaringan, dan git state.

---

## Langkah 0 — Backup (di luar proyek)

Perintah:

```sh
mkdir -p ~/backup-json-schema/sesi-error-classification
cp security/error_classification.py ~/backup-json-schema/sesi-error-classification/
ls -la ~/backup-json-schema/sesi-error-classification/
```

Output asli:

```text
total 23
drwx------. 2 u0_a235 u0_a235  3452 Dec  3 17:06 .
drwx------. 5 u0_a235 u0_a235  3452 Dec  3 17:06 ..
-rw-------. 1 u0_a235 u0_a235 12537 Dec  3 17:06 error_classification.py
```

Status: berhasil, jadi saya lanjut.

---

## Langkah 1 — Baseline sebelum perubahan

Perintah:

```sh
cd ~/agentic-ai-zero && timeout 60 python -m pytest tests/test_retry_controller.py -q 2>&1 | tail -15; echo "rc=${PIPESTATUS[0]}"
```

Output asli:

```text
        result = legacy_classify("rate_limit")
        assert result == "rate_limit"
    
        result = legacy_classify("authentication_failure")
>       assert result == "authentication_failure"
E       AssertionError: assert 'internal_error' == 'authentication_failure'
E         
E         - authentication_failure
E         + internal_error

tests/test_retry_controller.py:476: AssertionError
=========================== short test summary info ============================
FAILED tests/test_retry_controller.py::test_phase3a_classify_from_exception
FAILED tests/test_retry_controller.py::test_phase3a_legacy_classify - Asserti...
2 failed, 22 passed in 0.16s
rc=1
```

Perintah:

```sh
cd ~/agentic-ai-zero && timeout 60 python -m pytest tests/test_json_schema_audit.py -q 2>&1 | tail -5; echo "rc=${PIPESTATUS[0]}"
```

Output asli:

```text
....................                                               [100%]
20 passed, 6 subtests passed in 0.24s
rc=0
```

Baseline sesuai kondisi yang diberikan owner: `2 failed, 22 passed, rc=1` dan `20 passed, 6 subtests passed, rc=0`.

---

## Langkah 2 — Struktur pemetaan sebelum diedit

Perintah:

```sh
sed -n '1,200p' security/error_classification.py
sed -n '200,358p' security/error_classification.py
```

Potongan output asli yang menentukan keputusan (cabang literal pertama):

```text
    # CLASSIFICATION LOGIC
    if error_lower in (
        "auth",
        "auth_failure",
        "invalid_key",
        "bad_credentials",
        "unauthorized",
    ):
        classification = ErrorClassification.AUTHENTICATION_FAILURE
        retryability = Retryability.NON_RETRYABLE
        fallback_eligibility = FallbackEligibility.INELIGIBLE
```

Potongan output asli untuk jalur exception dan helper legacy:

```text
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
```

```text
# Backward compatibility helper
def legacy_classify(error_type: str) -> str:
    """
    DEPRECATED: Gunakan classify_error() baru.
    Hanya untuk migrasi kode lama yang masih menggunakan string sederhana.
    """
    classification, _, _, _ = classify_error(error_type)
    return classification.value
```

Analisis: pemetaan literal adalah tuple sederhana di dalam cabang `if` pertama, bukan logika kompleks. `exception_map` sudah menerjemahkan `AuthenticationError` menjadi `"authentication_failure"`, tetapi literal itu belum dikenali `classify_error`, sehingga jatuh ke `INTERNAL_ERROR`. Karena itu cukup satu entri pada tuple; urutan cabang dan pemetaan lain tidak berubah. Saya tidak berhenti karena struktur memungkinkan perubahan minimal.

---

## Langkah 3 — Perubahan minimal dan diff

Perubahan yang diterapkan: menambah `"authentication_failure",` setelah `"auth_failure",` dalam tuple cabang pertama.

Perintah:

```sh
diff ~/backup-json-schema/sesi-error-classification/error_classification.py security/error_classification.py
```

Output asli:

```text
81a82
>         "authentication_failure",

Exit code: 1
```

Satu baris ditambahkan, nol baris dihapus atau diubah. `Exit code: 1` adalah perilaku normal `diff` saat ada perbedaan. Tidak ada entri tambahan di `exception_map` karena pemetaan `AuthenticationError → authentication_failure` sudah ada.

---

## Langkah 4 — Test regresi baru, gagal sebelum perubahan lalu lulus sesudahnya

File baru: `tests/test_error_classification_regression.py` (3 test). Saya menuliskannya **sebelum** mengubah file produksi, lalu menjalankannya terhadap kode lama.

Perintah sebelum perubahan:

```sh
cd ~/agentic-ai-zero && timeout 60 python -m pytest tests/test_error_classification_regression.py -q 2>&1 | tail -10; echo "rc=${PIPESTATUS[0]}"
```

Output asli (sebelum perubahan):

```text
        classification, _, _, _ = classify_from_exception(AuthenticationError("x"))
>       assert classification == ErrorClassification.AUTHENTICATION_FAILURE
E       AssertionError: assert <ErrorClassification.INTERNAL_ERROR: 'internal_error'> == <ErrorClassification.AUTHENTICATION_FAILURE: 'authentication_failure'>
E        +  where <ErrorClassification.AUTHENTICATION_FAILURE: 'authentication_failure'> = ErrorClassification.AUTHENTICATION_FAILURE

tests/test_error_classification_regression.py:28: AssertionError
=========================== short test summary info ============================
FAILED tests/test_error_classification_regression.py::test_legacy_classify_authentication_failure
FAILED tests/test_error_classification_regression.py::test_classify_from_exception_authentication_error
2 failed, 1 passed in 0.10s
rc=1
```

Test `test_legacy_classify_rate_limit_tidak_berubah` sudah lulus sebelum perubahan, membuktikan pemetaan `rate_limit` tidak berubah.

Perintah sesudah perubahan:

```sh
cd ~/agentic-ai-zero && timeout 60 python -m pytest tests/test_error_classification_regression.py -q 2>&1 | tail -10; echo "rc=${PIPESTATUS[0]}"
```

Output asli (sesudah perubahan):

```text
...                                                                      [100%]
3 passed in 0.07s
rc=0
```

---

## Langkah 5 — Verifikasi akhir

### `tests/test_retry_controller.py`

Perintah:

```sh
cd ~/agentic-ai-zero && timeout 60 python -m pytest tests/test_retry_controller.py -q 2>&1 | tail -15; echo "rc=${PIPESTATUS[0]}"
```

Output asli:

```text
........................                                                 [100%]
24 passed in 0.09s
rc=0
```

### `tests/test_error_classification_regression.py`

Perintah:

```sh
cd ~/agentic-ai-zero && timeout 60 python -m pytest tests/test_error_classification_regression.py -q 2>&1 | tail -10; echo "rc=${PIPESTATUS[0]}"
```

Output asli:

```text
...                                                                      [100%]
3 passed in 0.07s
rc=0
```

### `tests/test_json_schema_audit.py` (baseline yang tidak boleh rusak)

Perintah:

```sh
cd ~/agentic-ai-zero && timeout 60 python -m pytest tests/test_json_schema_audit.py -q 2>&1 | tail -5; echo "rc=${PIPESTATUS[0]}"
```

Output asli:

```text
....................                                               [100%]
20 passed, 6 subtests passed in 0.25s
rc=0
```

Nilai tetap `20 passed, 6 subtests passed`, sama dengan baseline Langkah 1. Aturan berhenti tidak terpicu.

### Diff final terhadap backup

Perintah:

```sh
cd ~/agentic-ai-zero && diff ~/backup-json-schema/sesi-error-classification/error_classification.py security/error_classification.py
```

Output asli:

```text
81a82
>         "authentication_failure",

Exit code: 1
```

---

## Status per test

| Test | Sebelum | Sesudah | Status |
|---|---|---|---|
| `test_phase3a_classify_from_exception` | gagal (`INTERNAL_ERROR` ≠ `AUTHENTICATION_FAILURE`) | termasuk dalam `24 passed, rc=0` | **LULUS** |
| `test_phase3a_legacy_classify` | gagal (`internal_error` ≠ `authentication_failure`) | termasuk dalam `24 passed, rc=0` | **LULUS** |
| `test_legacy_classify_authentication_failure` (baru) | gagal | lulus | **LULUS** |
| `test_legacy_classify_rate_limit_tidak_berubah` (baru) | lulus | lulus | **LULUS** |
| `test_classify_from_exception_authentication_error` (baru) | gagal | lulus | **LULUS** |
| `tests/test_json_schema_audit.py` | `20 passed, 6 subtests passed, rc=0` | `20 passed, 6 subtests passed, rc=0` | **TIDAK BERUBAH** |

Tidak ada assertion yang diubah di test yang sudah ada. Satu-satunya file test baru adalah `tests/test_error_classification_regression.py`.

## Risiko tersisa

1. Perubahan hanya mencakup literal `"authentication_failure"`; alias lain tetap tidak berubah, sesuai izin owner.
2. `classify_from_exception` tidak diubah secara eksplisit; perbaikannya terjadi karena `exception_map` sudah menghasilkan literal yang kini dikenali. Jika di masa depan `exception_map` diubah, regresi perlu dijalankan ulang.
3. Cakupan verifikasi hanya tiga file test yang diperintahkan. Suite penuh tidak dijalankan pada tahap ini.
4. `AMBIGUOUS_EXECUTION` tidak termasuk tahap ini dan tetap menunggu keputusan owner; saya tidak menyentuhnya.
5. llama-server / G3 / G4 tidak termasuk tahap ini; tidak ada server yang dimulai dan tidak ada request jaringan.
6. Git state tidak diubah: tidak ada `git add`, `commit`, `reset`, `checkout`, `stash`, atau perubahan identity.
7. Tidak ada file produksi lain yang diubah; bukti terbatas pada diff satu baris terhadap backup.

## Penutup

Semua angka di laporan ini berasal dari perintah yang saya jalankan sendiri pada tahap ini. Tidak ada hasil yang disalin dari laporan lama. Perubahan selesai dalam batas izin yang dikutip di atas.
