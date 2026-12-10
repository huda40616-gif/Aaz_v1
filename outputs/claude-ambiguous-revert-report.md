# Laporan Pengembalian Perilaku `AMBIGUOUS_EXECUTION`

Tanggal: 2026-12-03  
Lingkungan: Termux, Python 3.14, pytest 9.2.0  
Proyek: `~/agentic-ai-zero`  
Backup: `~/backup-json-schema/sesi-ambiguous/circuit_breaker.py`

## Keputusan owner (dikutip)

> "AMBIGUOUS_EXECUTION: KEMBALIKAN ke perilaku lama (self._failure_count += 1) sampai ada dokumen kontrak formal."

Saya melaksanakan persis pengembalian itu. Tidak ada perubahan lain pada file produksi, tidak ada perubahan pada `tests/*`, tidak ada git state yang diubah, tidak ada llama-server yang dimulai, tidak ada `resume()`, tool nyata, jaringan, atau pembacaan file sensitif.

---

## Langkah 0 — Backup

Perintah:

```sh
mkdir -p ~/backup-json-schema/sesi-ambiguous && cp router/circuit_breaker.py ~/backup-json-schema/sesi-ambiguous/ && ls -la ~/backup-json-schema/sesi-ambiguous/
```

Output asli:

```text
total 27
drwx------. 2 u0_a235 u0_a235  3452 Dec  3 17:11 .
drwx------. 6 u0_a235 u0_a235  3452 Dec  3 17:11 ..
-rw-------. 1 u0_a235 u0_a235 17698 Dec  3 17:11 circuit_breaker.py
```

Status: berhasil.

## Langkah 1 — Baseline sebelum perubahan

Perintah:

```sh
cd ~/agentic-ai-zero && timeout 60 python -m pytest tests/test_circuit_breaker.py tests/test_cooldown_manager.py -q 2>&1 | tail -15; echo "rc=${PIPESTATUS[0]}"
```

Output asli:

```text
...............................................                          [100%]
47 passed in 0.17s
rc=0
```

## Langkah 2 — Blok yang ditemukan

Perintah:

```sh
grep -n "AMBIGUOUS" router/circuit_breaker.py
```

Output asli:

```text
142:            # AMBIGUOUS_EXECUTION must not trigger automatic re-execution behavior
144:            if error_classification == ErrorClassification.AMBIGUOUS_EXECUTION:
```

Perintah:

```sh
sed -n '136,155p' router/circuit_breaker.py
```

Output asli:

```text
        with self._lock:

            # USER_CANCELLED must not increase provider failure count
            if error_classification == ErrorClassification.USER_CANCELLED:
                return False, 0

            # AMBIGUOUS_EXECUTION must not trigger automatic re-execution behavior
            # at the breaker level; this is handled by the retry controller
            if error_classification == ErrorClassification.AMBIGUOUS_EXECUTION:
                # Sesuai kontrak PHASE3C: status ambigu tidak menambah failure_count,
                # tidak membuka circuit, dan tidak memicu eksekusi ulang otomatis.
                return False, 0

            # INVALID_REQUEST must not be treated as provider outage
            if error_classification == ErrorClassification.INVALID_REQUEST:
                # Do not increment failure count; this is a client error, not provider outage
                return False, 0

            # Authentication failure follows explicit security policy
            # (handled at higher level; here we just track)
```

Blok memang berisi komentar "Sesuai kontrak PHASE3C" dan tidak memuat `self._failure_count += 1`, sesuai deskripsi owner.

## Langkah 3 — Perubahan yang diterapkan

Hanya blok di atas yang diganti dengan teks lama:

```python
            if error_classification == ErrorClassification.AMBIGUOUS_EXECUTION:
                # Still count as failure for breaker purposes but don't auto-retry
                # The fallback is to manual review, not circuit transition
                # Still increment failure count for tracking but don't open circuit
                self._failure_count += 1
                return False, 0
```

`threading.RLock()` tidak disentuh; itu perbaikan terpisah yang harus tetap ada.

## Langkah 4 — Diff terhadap backup

Perintah:

```sh
diff ~/backup-json-schema/sesi-ambiguous/circuit_breaker.py router/circuit_breaker.py
```

Output asli:

```text
145,146c145,148
<                 # Sesuai kontrak PHASE3C: status ambigu tidak menambah failure_count,
<                 # tidak membuka circuit, dan tidak memicu eksekusi ulang otomatis.
---
>                 # Still count as failure for breaker purposes but don't auto-retry
>                 # The fallback is to manual review, not circuit transition
>                 # Still increment failure count for tracking but don't open circuit
>                 self._failure_count += 1

Exit code: 1
```

Diff hanya mencakup blok `AMBIGUOUS_EXECUTION`. `Exit code: 1` adalah perilaku normal `diff` saat ada perbedaan. Tidak ada perubahan pada baris `RLock`.

## Langkah 5 — Verifikasi setelah perubahan

Perintah:

```sh
cd ~/agentic-ai-zero && timeout 60 python -m pytest tests/test_circuit_breaker.py tests/test_cooldown_manager.py -q 2>&1 | tail -15; echo "rc=${PIPESTATUS[0]}"
```

Output asli:

```text
    def test_tc17_ambiguous_execution_no_auto_reexecute():
        """TC17: Ambiguous execution does not cause automatic re-execution."""
        breaker = make_breaker(failure_threshold=1)
        # AMBIGUOUS_EXECUTION should not trigger circuit opening
        should_open, _ = breaker.record_failure(ErrorClassification.AMBIGUOUS_EXECUTION)
        assert should_open is False
>       assert breaker.failure_count == 0  # Failure count should not increase
        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E       assert 1 == 0
E        +  where 1 = <router.circuit_breaker.CircuitBreaker object at 0x7dda5bc950>.failure_count

tests/test_circuit_breaker.py:402: AssertionError
=========================== short test summary info ============================
FAILED tests/test_circuit_breaker.py::test_tc17_ambiguous_execution_no_auto_reexecute
1 failed, 46 passed in 0.20s
rc=1
```

---

## Status

| Item | Status | Bukti |
|---|---|---|
| Backup Langkah 0 | **BERHASIL** | `ls -la` menampilkan `circuit_breaker.py`, 17698 byte |
| Baseline Langkah 1 | **LULUS** | `47 passed in 0.17s`, `rc=0` |
| Pengembalian sesuai keputusan owner | **DILAKUKAN** | Diff hanya menambah `self._failure_count += 1` dan komentar lama |
| `RLock` tetap ada | **TIDAK BERUBAH** | Tidak muncul dalam diff terhadap backup |
| Verifikasi Langkah 5 | **FAIL** | `test_tc17_ambiguous_execution_no_auto_reexecute`, `assert 1 == 0`, `1 failed, 46 passed`, `rc=1` |
| Tindak lanjut perbaikan | **BERHENTI** | Aturan owner: catat pesan asli dan berhenti; assertion test tidak diubah |

Kegagalan ini **langsung disebabkan** oleh pengembalian yang diminta owner: `test_tc17` menuntut `failure_count == 0`, sedangkan perilaku lama menambahnya menjadi 1. Saya tidak mengubah assertion dan tidak mencari cara mengakali test.

## Risiko dan keputusan yang masih dibutuhkan

1. Konflik antara perilaku lama yang diperintahkan owner dan `test_tc17` yang masih mengharapkan `failure_count == 0`. Perlu keputusan owner: ubah assertion/test pada sesi berizin, atau terima FAIL ini sampai dokumen kontrak formal tersedia.
2. `PHASE3C_OWNER_IMPLEMENTATION_REPORT.md` masih memuat pernyataan bahwa `AMBIGUOUS_EXECUTION` tidak menambah `failure_count` (baris 106, 290, 299). Owner menyatakan dokumen kontrak formal belum ada; dokumen lama tersebut tetap bertentangan dengan kode saat ini. Saya tidak mengubahnya.
3. Cakupan verifikasi hanya dua file test yang diperintahkan. Suite penuh tidak dijalankan pada tahap ini.
4. Tidak ada perubahan pada `tests/*`, `security/*`, `agents/*`, `runtime/*`, `providers/*`, `PolicyEngine`, `DecisionParser`, atau llama-server. Tidak ada git add/commit/reset/checkout/stash.
5. Satu-satunya file baru di dalam proyek adalah laporan ini.

## Penutup

Seluruh angka di atas berasal dari perintah yang saya jalankan sendiri pada tahap ini. Tidak ada hasil yang disalin dari laporan lama. Saya berhenti setelah kegagalan verifikasi sesuai aturan, dan hanya menyampaikan laporan ini tanpa perbaikan lanjutan.
