# Laporan Tahap 2 — Stress Test CooldownManager dan Verifikasi Terbatas

Tanggal: 2026-12-03  
Lingkungan: Termux, Python 3.14, pytest 9.2.0  
Proyek: `~/agentic-ai-zero`  
Sifat: izin terbatas, read-only terhadap proyek. Satu-satunya file yang dibuat di dalam proyek adalah laporan ini. Skrip stress test berada di luar proyek.

---

## 1. Status gate

| Gate | Status | Alasan dari eksekusi tahap ini |
|---|---|---|
| G1 — audit read-only | **PASS** | Konstruktor `CooldownManager` (baris 330–360), `set_cooldown` (baris 364–381), dan `_calculate_delay_ms` (baris 412–426) dibaca; stress test 8 thread dibuat di luar proyek dan dijalankan. |
| G2 — unit/compatibility/integrasi | **PARSIAL** | Dua perintah yang diizinkan: `20 passed, 6 subtests passed, rc=0` dan `47 passed, rc=0`. `test_retry_controller.py` dan `test_agent_loop.py` **tidak** dijalankan pada tahap ini, jadi cakupan G2 tidak penuh. Tidak ada angka yang disalin dari laporan lama. |
| G3 — loopback llama-server | **NOT_RUN** | Tahap ini tidak memanggil `curl` dan tidak memulai server. Owner menyatakan server tidak berjalan. |
| G4 — E2E | **NOT_RUN** | G3 tidak dijalankan; `resume()`, tool nyata, dan jaringan dilarang. |
| G5 — security regression | **PASS** | `tests/test_json_schema_audit.py` dijalankan sendiri: `20 passed, 6 subtests passed, rc=0`. File ini memuat `test_g5_decision_parser_rejects_unsafe_inputs` (6 subTest), `test_g5_policy_fail_closed_tool_tanpa_schema`, dan `test_g5_tool_nyata_tidak_dieksekusi` — semuanya termasuk dalam hasil tersebut. |
| G6 — laporan dengan bukti mentah | **PASS** | File ini adalah laporan baru; tidak menimpa laporan lain. |

---

## 2. Output mentah

### 2.1 Persiapan (read-only)

Perintah:

```sh
sed -n '320,365p' router/circuit_breaker.py
```

Output asli (potongan yang relevan):

```text
class CooldownManager:
    """Cooldown Manager — Mengelola durasi cooldown per-provider.
...
    def __init__(
        self,
        default_base_ms: int = 1000,
        default_max_ms: int = 60000,
        jitter_percent: int = 25,
        clock: Optional[Callable[[], float]] = None,
        rng: Optional[Any] = None,
    ) -> None:
...
        self._clock = clock or time.time
        self._rng = rng or __import__("random").Random()

        # Provider-specific cooldown tracking
        # provider_id -> cooldown_deadline (epoch float)
        self._cooldown_deadlines: Dict[str, float] = {}
        self._lock = threading.Lock()

    # --- Per-Provider Cooldown ---

    def set_cooldown(self, provider_id: str, base_ms: Optional[int] = None, max_ms: Optional[int] = None) -> None:
```

Perintah:

```sh
ls -ld /tmp /data/data/com.termux/files/usr/tmp/opencode
```

Output asli:

```text
drwx------. 3 u0_a235 u0_a235 3452 Dec  3 15:19 /data/data/com.termux/files/usr/tmp/opencode
drwxrwx--x. 2 shell   shell     40 Jan  1  1970 /tmp
```

Skrip ditempatkan di `/data/data/com.termux/files/usr/tmp/opencode/cooldown-stress.py` — direktori temp yang disetujui harness, di luar `~/agentic-ai-zero`. `/tmp` pada Termux adalah direktori milik `shell` dan tidak dipakai untuk menghindari izin yang tidak perlu.

### 2.2 Skrip stress test (isi lengkap)

```python
"""Stress test read-only untuk CooldownManager di circuit_breaker.py.

Skrip ini berada di luar proyek, tidak menulis file, tidak memakai jaringan,
tidak menjalankan AgentLoop/tool, dan memakai clock/RNG sintetis.
"""

import random
import sys
import threading
import time

PROJECT_ROOT = "/data/data/com.termux/files/home/agentic-ai-zero"
sys.path.insert(0, PROJECT_ROOT)

from router.circuit_breaker import CooldownManager  # noqa: E402

THREADS = 8
barrier = threading.Barrier(THREADS)
results = {}
errors = {}

cm = CooldownManager(clock=lambda: 1000.0, rng=random.Random(42), jitter_percent=25)


def worker(index):
    try:
        barrier.wait()
        cm.set_cooldown(f"provider-{index}")
        results[index] = "ok"
    except BaseException as exc:  # sengaja lebar untuk merekam apa pun
        errors[index] = f"{type(exc).__name__}: {exc}"


started = time.monotonic()
threads = [
    threading.Thread(target=worker, args=(i,), name=f"stress-{i}")
    for i in range(THREADS)
]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()

elapsed = time.monotonic() - started
print(f"threads_started={len(threads)}")
print(f"threads_alive_after_join={sum(t.is_alive() for t in threads)}")
print(f"successes={len(results)} errors={len(errors)}")
print(f"deadlines={len(cm.to_dict()['cooldown_deadlines'])}")
print(f"elapsed_seconds={elapsed:.4f}")
if errors:
    print(f"error_detail={errors}")
print("STRESS_DONE")
```

Catatan desain: `threading.Barrier(8)` menyamakan titik mulai delapan thread; `join()` tanpa timeout membiarkan proses menggantung bila terjadi deadlock, sehingga `timeout 60` pada shell akan menghasilkan `rc=124`. Tidak ada `sleep`, file, jaringan, tool nyata, atau `AgentLoop.resume()`.

### 2.3 Stress test — hasil eksekusi

Perintah:

```sh
timeout 60 python /data/data/com.termux/files/usr/tmp/opencode/cooldown-stress.py; echo "rc=$?"
```

Output asli:

```text
threads_started=8
threads_alive_after_join=0
successes=8 errors=0
deadlines=8
elapsed_seconds=0.0318
STRESS_DONE
rc=0
```

Interpretasi: delapan thread mulai bersamaan, delapan selesai, tidak ada thread yang tetap alive setelah `join()`, tidak ada exception, delapan deadline tercatat, dan proses selesai dalam 0,0318 detik. **Tidak ada timeout (`rc=0`, bukan 124), jadi deadlock tidak terbukti** pada jalur `set_cooldown` dengan 8 thread konkuren.

### 2.4 Test JSON Schema / G5

Perintah persis:

```sh
timeout 60 python -m pytest tests/test_json_schema_audit.py -q; echo "rc=$?"
```

Output asli:

```text
....................                                               [100%]
20 passed, 6 subtests passed in 0.23s
rc=0
```

Bukti bahwa test G5 memang berada dalam file yang dijalankan:

```sh
grep -n "def test_g5\|def test_claim_1\|subTest" tests/test_json_schema_audit.py | head -20
```

Output asli:

```text
42:    def test_claim_1_schema_ada(self):
156:    def test_claim_10_provider_lama_tanpa_schema(self):
200:    def test_claim_11_provider_tidak_dukung(self):
291:    def test_g5_decision_parser_rejects_unsafe_inputs(self):
321:            with self.subTest(case=name):
326:    def test_g5_policy_fail_closed_tool_tanpa_schema(self):
330:    def test_g5_tool_nyata_tidak_dieksekusi(self):
```

### 2.5 Test circuit breaker dan cooldown manager

Perintah persis:

```sh
timeout 60 python -m pytest tests/test_circuit_breaker.py tests/test_cooldown_manager.py -q; echo "rc=$?"
```

Output asli:

```text
...............................................                          [100%]
47 passed in 0.31s
rc=0
```

---

## 3. Temuan `CooldownManager` setelah stress test

**Deadlock tidak terbukti.** Bukti baru tahap ini adalah eksekusi 8 thread konkuren dengan `Barrier`, `rc=0`, `threads_alive_after_join=0`, `successes=8`, `errors=0`, `deadlines=8`, `elapsed_seconds=0.0318`. Jika lock bersifat non-reentrant dan dipanggil bersarang dari dalam blok `with self._lock`, salah satu thread akan tetap menahan lock dan `join()` tidak akan selesai, sehingga `timeout 60` akan menghasilkan `rc=124`. Itu tidak terjadi.

Batas bukti: ini membuktikan jalur `set_cooldown` pada konkurensi 8 thread dengan clock dan RNG sintetis. Tidak ada jaminan untuk jumlah thread lain, kombinasi metode lain, atau lingkungan berbeda. Saya **tidak** mengubah `threading.Lock()` menjadi `RLock()` dan tidak mengubah file mana pun di `router/`.

`CircuitBreaker` tetap memakai `RLock` (baris 86) sebagaimana kondisi yang diberikan owner; saya tidak menguji ulang deadlock `record_failure` pada tahap ini.

---

## 4. `AMBIGUOUS_EXECUTION`

Perubahan pada `router/circuit_breaker.py` yang membuat `AMBIGUOUS_EXECUTION` tidak menambah `failure_count` **belum disetujui owner**. Sesuai instruksi, saya tidak memperluasnya, tidak mengubahnya, dan tidak menyatakannya sebagai perbaikan terverifikasi. Test `test_circuit_breaker.py` ikut lulus dalam perintah `47 passed, rc=0`, tetapi itu hanya bukti eksekusi test, bukan bukti persetujuan owner. Kontrak tertulis tetap berada di `PHASE3C_OWNER_IMPLEMENTATION_REPORT.md` (baris 106, 290, 299), seperti dicatat pada tahap sebelumnya; saya tidak menyalin angka test lama sebagai bukti tahap ini.

---

## 5. Daftar keputusan owner yang masih dibutuhkan

1. **`security/error_classification.py`** — dua test `test_retry_controller.py` masih gagal karena literal `authentication_failure` tidak dikenali. File dilarang diubah pada tahap ini, jadi saya tidak menjalankan perbaikan dan tidak melonggarkan assertion. Perlu keputusan apakah akan diizinkan pada sesi terpisah.
2. **`AMBIGUOUS_EXECUTION`** — persetujuan atas perubahan yang sudah ada di `router/circuit_breaker.py`. Kontrak dokumen mendukung perilaku itu, tetapi persetujuan owner belum diberikan.
3. **llama-server `127.0.0.1:8080`** — tidak berjalan dan dilarang dimulai oleh saya. Diperlukan penyiapan oleh pihak berwenang agar G3/G4 dapat dijalankan.
4. **Dua test `resume()`** di `tests/test_agent_loop.py` — dilarang dijalankan; perlu otoritas eksplisit terpisah jika ingin diuji.
5. **Cakupan G2 penuh** — tahap ini hanya menjalankan dua file test yang diizinkan. Jika G2 ingin dinyatakan PASS penuh, owner perlu menentukan test mana yang boleh dijalankan dan bagaimana menangani dua failure yang diblokir.
6. **Git checkpoint** — state git tetap untracked; tidak ada `git add`/`commit` karena tidak diizinkan dan syaratnya belum terpenuhi.

---

## 6. Risiko tersisa

- G2 hanya **PARSIAL** pada tahap ini; `test_retry_controller.py` dan `test_agent_loop.py` tidak dijalankan di sini.
- G3/G4 **NOT_RUN**; desain skema `oneOf` belum diuji terhadap model nyata.
- Stress test hanya mencakup `set_cooldown` dengan 8 thread; bukan jaminan untuk semua metode `CooldownManager` atau beban lebih tinggi.
- `CooldownManager` tetap memakai `threading.Lock()`; statusnya "deadlock tidak terbukti", bukan "mustahil deadlock".
- Perubahan `AMBIGUOUS_EXECUTION` masih menunggu persetujuan owner.
- Tidak ada perubahan produksi pada tahap ini; bukti perubahan sebelumnya hanya dapat diverifikasi dengan `diff` terhadap `~/backup-json-schema/sesi-besar/`.
- Tidak ada secret yang dibaca, jaringan eksternal yang diakses, tool nyata yang dijalankan, atau perubahan git yang dilakukan.

---

## Penutup

Seluruh angka di laporan ini berasal dari perintah yang saya jalankan sendiri pada tahap ini. Tidak ada hasil pengujian yang disalin dari laporan sebelumnya. Tidak ada langkah yang memerlukan perubahan file produksi, sehingga aturan berhenti tidak terpicu.
