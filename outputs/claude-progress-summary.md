# Ringkasan Capaian Proyek — Agentic AI Zero

Tanggal audit: 2026-12-03 (WIB, UTC+7). Lingkup: `~/agentic-ai-zero`, Termux/Android ARM64.

Sifat: **audit baca-saja**. Tidak ada test, `curl`, G4, server, atau perintah yang mengubah state yang dijalankan pada sesi ini. Tidak ada `.env`, `opencode.json`, `freellmapi-secret-plan.json`, atau environment variable secara keseluruhan yang dibaca. Satu-satunya file yang ditulis adalah laporan ini; laporan lama tidak ditimpa.

Sumber yang dibaca (hanya ringkasan, status gate, dan output mentahnya):

- `outputs/claude-stage-verification-report.md`
- `outputs/claude-error-classification-report.md`
- `outputs/claude-ambiguous-final-decision-report.md`
- `outputs/claude-suite-run-report.md` (nama yang ada; bukan `claude-suite-rerun-report.md`)
- `outputs/claude-g3-loopback-report.md`
- `outputs/claude-g4-e2e-report.md`
- `outputs/claude-g4-e2e-rerun-report.md`
- `outputs/claude-latency-diagnosis-report.md`
- `outputs/claude-g4-variance-report.md`
- `outputs/claude-timeout-location-report.md`
- `outputs/claude-capacity-investigation-report.md`
- `outputs/claude-inference-sampling-report.md`
- `outputs/claude-cold-start-report.md`

---

## 1. Tabel capaian per area

| Area | Yang terbukti (kutipan output asli) | Yang belum terbukti | Yang dilarang / tidak dijalankan |
|---|---|---|---|
| Pemetaan `authentication_failure` | Sebelum: `2 failed, 22 passed in 0.16s`, `rc=1`. Sesudah: `24 passed in 0.09s`, `rc=0`. Test regresi baru: `3 passed in 0.07s`, `rc=0`. Baseline JSON Schema tetap: `20 passed, 6 subtests passed in 0.25s`, `rc=0`. Diff: `81a82 > "authentication_failure",`. | Bahwa alias error lain juga benar; hanya literal `"authentication_failure"` yang diuji. | Mengubah assertion test retry; memperluas ke alias lain; menyentuh `AMBIGUOUS_EXECUTION` pada tahap itu. |
| `AMBIGUOUS_EXECUTION` + `RLock` | `47 passed in 0.17s`, `rc=0`. File identik dengan backup `sesi-ambiguous`: `diff_rc=0`. Blok lama `self._failure_count += 1` sudah tidak ada. | Kontrak/dokumen formal `AMBIGUOUS_EXECUTION`; laporan menyebut owner masih mempertanyakan status dokumentasi formal. | Memperluas perubahan ke bagian `router/*` lain; mengubah assertion `test_tc17`. |
| Suite regresi | `464 passed, 2 deselected, 31 subtests passed in 7.14s`, `pytest_rc=0`. Tidak ada `FAILED`/`ERROR` pada output. | G2 penuh: 2 test `resume()` tidak dijalankan, sehingga status laporan adalah **PARSIAL**, bukan PASS. | Menjalankan `AgentLoop.resume()`; menjalankan perintah literal tanpa `--deselect`. |
| G3 — loopback llama-server | 9 request `HTTP_STATUS: 200`; skema `final` valid 3/3; `oneOf` valid 3/3 dengan `valid_json_schema_c: True (alternatif 2 (tool/arguments))`; tidak ada HTTP error. | Perilaku di bawah beban/AgentLoop; G3 hanya membuktikan server loopback menerima skema, bukan G4. | Menjalankan tool nyata; request ke alamat selain `127.0.0.1`; mengubah desain skema. |
| G4 — end-to-end `AgentLoop.start()` | NameError awal terdokumentasi: `NameError: name 'Optional' is not defined`. Rerun mencapai provider dan menghasilkan `ProviderError: Request ke llama-server timeout.` | Stabilitas G4: `12 completed, 3 failed dari 15 run (20% failed)` pada uji varians; `0 completed, 3 failed` pada sampling; `0 completed, 3 failed` pada cold start. Tidak ada sesi 3/3 stabil. | Mengulang G4 lebih dari sekali per sesi; `resume()`; tool nyata; shell action; mengubah timeout/skrip. |
| Latensi dan timeout | Default `timeout_seconds: int = 30` di `runtime/config.py:21`; override `AAZ_TIMEOUT_SECONDS` di `runtime/config.py:57`; dipakai di `providers/local_llm.py:131` dan `providers/freellmapi.py:92`. | Bahwa timeout/latensi adalah penyebab: run gagal tidak punya `total time`; run sukses tercatat `3.421,63–20.491,42 ms`; kegagalan berasosiasi dengan `cancel task` sekitar 30 detik, bukan bukti sebab-akibat. | Mengubah `timeout_seconds`/`AAZ_TIMEOUT_SECONDS`; menambah logging ke skrip G4; request kontrol berulang. |
| Kapasitas dan termal | `nproc = 8`; `MemTotal: 7577912 kB`; `MemAvailable: 2332148 kB`; model `428730208` byte; RSS `llama-server` stabil `380748 kB`; suhu zona CPU `49,6–53,5 °C`; semua `cooling_device` yang diperiksa `cur_state = 0`. | “Kapasitas tidak cukup” tidak didukung output. Throttle aktual, frekuensi CPU, dan suhu seluruh zona tetap **tidak terbaca**. | Snapshot saat inferensi; membaca frekuensi/throttle; mengubah `-np`/`-t`/restart server. |
| Panas vs kegagalan G4 | Suhu maksimum 4 zona naik dari `53,5 °C` (pra-run) ke `61,2 / 62,8 / 62,4 °C`; cold start: awal `50,0 °C` (zona 10), lalu `57,0 °C` saat awal run-1. | Sebab-akibat: run-1 yang paling dingin juga **gagal**; tidak ada run berhasil sebagai pembanding; kondisi dingin hilang sebelum run-1. Status: **belum cukup bukti**. | Menjalankan G4 lagi tanpa keputusan owner; mengubah parameter pendinginan/timeout. |
| G5 — security regression | — | Belum ada test keamanan yang dijalankan pada laporan yang dibaca; laporan verifikasi tahap mencatat G5 `NOT_RUN`. | Menjalankan test keamanan di luar izin; mengubah kebijakan/parser. |
| Bukti dan dokumentasi | Laporan verifikasi tahap memuat output mentah Langkah 0–4 dan menyebut G6 PASS untuk laporannya sendiri. Laporan lain juga memuat output mentah per langkah. | Audit independen yang memverifikasi seluruh laporan sekaligus; status G6 untuk keseluruhan proyek belum diaudit ulang. | Menyalin angka laporan lama tanpa output; menyatakan PASS dari `rc=0` skrip. |

### 1.1 Perbaikan yang benar-benar terbukti

1. **Pemetaan `authentication_failure`**: satu baris ditambahkan, dua test lama yang gagal menjadi lulus, tiga test regresi lulus, dan baseline JSON Schema tidak berubah. Bukti sebelum/sesudah tercantum di tabel di atas.
2. **Perilaku `AMBIGUOUS_EXECUTION` dan `RLock`**: file identik dengan backup `sesi-ambiguous` (`diff_rc=0`) dan `47 passed`, `rc=0`. Ini membuktikan kode dan test yang dijalankan konsisten; persetujuan dokumen kontrak formal tetap terpisah.
3. **Suite yang dijalankan**: `464 passed`, `31 subtests passed`, `pytest_rc=0`. Ini membuktikan tidak ada kegagalan pada test yang dijalankan, tetapi **bukan** G2 penuh karena dua test `resume()` tidak dijalankan.
4. **G3 loopback**: server menerima skema `final` dan `oneOf`; 9/9 request HTTP 200. Ini membuktikan kompatibilitas server pada prompt sintetis, bukan stabilitas AgentLoop.
5. **Lokasi timeout**: default 30 detik dan titik pemakaiannya terbukti dari output `grep`/`sed`, bukan dari asumsi.

### 1.2 Perbaikan/klaim yang belum terbukti

1. **G4 stabil**: tidak ada sesi yang menghasilkan 3/3 `completed`. Uji varians: 3 dari 15 run gagal. Sampling: 0 dari 3 berhasil. Cold start: 0 dari 3 berhasil.
2. **Panas menyebabkan kegagalan**: run-1 yang paling dingin juga gagal; tidak ada run berhasil pembanding; kondisi dingin hilang sebelum run-1. Status yang diizinkan: **belum cukup bukti**.
3. **Latensi/timeout menyebabkan kegagalan**: kegagalan berasosiasi dengan pembatalan sekitar 30 detik, tetapi run gagal tidak menghasilkan `total time`; run sukses selesai 3,4–20,5 detik. Mekanisme sebab-akibat **tidak terverifikasi**.
4. **Kapasitas perangkat tidak cukup**: output justru menunjukkan RAM tersedia 2,22 GiB, model 409 MiB, RSS 372 MiB, 8 CPU, dan cooling state 0. Klaim ini **tidak didukung**.
5. **Deadlock `CooldownManager`**: laporan verifikasi tahap menyatakan deadlock **tidak terbukti** pada jalur `set_cooldown → _calculate_delay_ms`; tidak ada stress test thread khusus.
6. **Gejala NameError hilang**: rerun mencapai provider (`ProviderError`), jadi NameError tidak lagi muncul. Namun diff/perbaikan kode yang menghilangkannya tidak didokumentasikan dalam laporan yang dibaca.

### 1.3 Yang dilarang selama audit

- Mengubah file proyek: kode, test, konfigurasi, skrip, timeout, `AAZ_TIMEOUT_SECONDS`.
- Menjalankan `AgentLoop.resume()`, tool nyata, shell action di dalam AgentLoop, atau request selain `127.0.0.1`.
- Memulai, menghentikan, atau memulai ulang `llama-server`; menghentikan proses selain sampler sendiri.
- Menjalankan G4 lebih dari sekali per sesi; menjalankan `pytest`/`curl` pada sesi audit ini.
- Membaca `.env`, `opencode.json`, `freellmapi-secret-plan.json`, atau environment variable secara keseluruhan.
- `git add`, `commit`, `reset`, `checkout`, `stash`.
- Menimpa laporan lama; menulis file selain laporan yang diminta.

---

## 2. Status gate G1–G6

| Gate | Status | Bukti satu baris | Batasan |
|---|---|---|---|
| G1 — audit kode dan dokumen | **PASS (klaim laporan verifikasi tahap)** | Laporan menyebut Langkah 0–2 dijalankan: state git, backup, kontrak `AMBIGUOUS_EXECUTION`, `_calculate_delay_ms`, dan `set_cooldown` dibaca. | Tidak diverifikasi ulang setelah perubahan `security/error_classification.py` dan keputusan `AMBIGUOUS_EXECUTION`. |
| G2 — unit/compatibility/integrasi | **PARSIAL** | `464 passed, 2 deselected, 31 subtests passed in 7.14s`, `pytest_rc=0`; 2 test `resume()` berstatus NOT_RUN. | Tidak boleh dibulatkan menjadi PASS penuh. |
| G3 — loopback llama-server | **PASS** | 9/9 request `HTTP_STATUS: 200`; skema `final` dan `oneOf` valid; `valid_json_schema_c: True`. | Hanya loopback dan prompt sintetis; bukan bukti G4. |
| G4 — end-to-end AgentLoop → llama-server | **FAIL** | Cold start: `0 completed, 3 failed` (`ProviderError`). Uji varians: `12 completed, 3 failed dari 15 run`. Rerun awal: 2 dari 3 gagal. | Ada kegagalan berulang; tidak boleh ditulis PASS dari satu run. |
| G5 — security regression | **NOT_RUN** | Laporan verifikasi tahap mencatat G5 `NOT_RUN`; tidak ada laporan berikutnya dalam daftar yang menjalankan security regression. | Belum ada bukti baru; status tidak boleh dinaikkan tanpa test. |
| G6 — laporan dengan bukti mentah | **PASS (untuk laporan verifikasi tahap)** | Laporan tersebut memuat output asli Langkah 0–4 dan menyebut dirinya G6 PASS. | Bukan audit independen seluruh laporan; laporan lain juga memuat output mentah tetapi tidak diaudit ulang sebagai satu gate. |

**Catatan:** `rc=0` pada skrip G4 hanya berarti skrip selesai, bukan gate lulus. Beberapa laporan sudah menyatakan hal ini secara eksplisit.

---

## 3. Keputusan owner

### 3.1 Keputusan yang sudah diambil

1. **Perubahan `security/error_classification.py` diizinkan**, hanya untuk menambah pemetaan `"authentication_failure" → AUTHENTICATION_FAILURE` plus test regresi; assertion test retry tidak diubah. Kutipan: *“IZIN (hanya tambah pemetaan "authentication_failure" -> AUTHENTICATION_FAILURE, plus test regresi; assertion test retry tidak diubah).”*
2. **`AMBIGUOUS_EXECUTION` dipertahankan pada perilaku baru**, pengembalian dibatalkan, dan blok dipulihkan dari backup `sesi-ambiguous`; `RLock` dipertahankan. Kutipan: *“Pertahankan baru, restore sesi-ambiguous (Recommended)”*.
3. **Sesi G3/G4 dijalankan dengan batas loopback**, tanpa memulai/menghentikan server, tanpa `resume()`, tanpa tool nyata, dan G4 satu kali per sesi. Ini tercermin pada bagian kepatuhan setiap laporan.
4. **Sampling dan cooldown diizinkan** pada sesi-sesi berikutnya, dengan file sampling hanya di direktori tmp dan tidak mengubah konfigurasi.

### 3.2 Keputusan yang masih terbuka

1. Apakah G4 dinyatakan **FAIL final** dan dibawa ke triase, atau menunggu uji tambahan?
2. Apakah timeout default sekitar **30 detik** dipertahankan, atau dinaikkan? (Laporan cold start dan sampling sama-sama mencatat pertanyaan ini belum terjawab.)
3. Apakah QA diizinkan menambah **instrumentasi** ke skrip G4: waktu mulai/selesai per run, sampling CPU/suhu saat run, dan pencatatan task server?
4. Apakah QA diizinkan mengulang **request kontrol** lebih dari satu sampel untuk memisahkan variasi latensi dari timeout klien?
5. Apakah uji **cold start** boleh diulang dengan G4 dijalankan segera setelah pembacaan dingin, tanpa jeda yang membuat suhu naik kembali?
6. Apakah dua test `resume()` tetap **NOT_RUN** permanen, atau akan ada izin terpisah?
7. Apakah QA diizinkan menjalankan **G5 security regression**, dan dengan perintah/test apa?
8. Apakah owner akan menetapkan **dokumen kontrak formal** untuk `AMBIGUOUS_EXECUTION`?
9. Apakah konfigurasi `llama-server` (`-np`, `-t`, `--parallel`) boleh diuji dengan restart, mengingat restart saat ini dilarang?
10. Apakah `AAZ_TIMEOUT_SECONDS=60` (jika digunakan pada uji pembanding) dipertahankan untuk pengujian berikutnya atau dikembalikan ke default?

---

## 4. Test NOT_RUN karena larangan owner

| Test | Alasan | Bukti |
|---|---|---|
| `tests/test_agent_loop.py::AgentLoopTests::test_approved_write_executes_then_completes` | **NOT_RUN (dilarang owner)** — memanggil `loop.resume(...)` di baris 115. | Laporan verifikasi tahap dan suite menyebut test ini dideselect; output suite: `2 deselected`. |
| `tests/test_agent_loop.py::AgentLoopTests::test_wrong_approval_id_does_not_execute` | **NOT_RUN (dilarang owner)** — memanggil `loop.resume(...)` di baris 153. | Sama; output suite: `2 deselected`. |

Tambahan yang berstatus NOT_RUN karena prasyarat/lingkup, bukan karena test itu sendiri gagal:

| Item | Alasan | Bukti |
|---|---|---|
| G3 pada laporan verifikasi tahap | Server belum berjalan: `curl ... exit=7`. | Laporan mencatat G3 `NOT_RUN`. |
| G4 pada laporan verifikasi tahap | Prasyarat G3 gagal; `resume()` dan tool nyata dilarang. | Laporan mencatat G4 `NOT_RUN`. |
| G5 security regression | Tidak ada perintah/test keamanan yang dijalankan pada laporan yang dibaca. | Laporan mencatat G5 `NOT_RUN`; tidak ada laporan berikutnya yang mengisi status ini. |
| Tool nyata / shell action di dalam AgentLoop | Dilarang owner; registry dibuat kosong (`registry_tools: []`). | Setiap laporan G4 mencantumkan registry kosong. |

---

## 5. Angka/klaim tanpa bukti mentah — “tidak terverifikasi”

| Angka/klaim | Sumber | Status |
|---|---|---|
| `2 failed, 431 passed, 29 deselected, 31 subtests passed`, `pytest_rc=1` | Dikutip di dalam laporan verifikasi tahap dari laporan sesi penuh sebelumnya. | **tidak terverifikasi** — output mentahnya tidak ada di laporan yang dibaca; hanya kutipan. |
| Rerun `AAZ_TIMEOUT_SECONDS=60`: `2 completed, 1 failed`; run-1 31,33 s, run-2 ~61 s (dibatalkan), run-3 38,12 s | Konteks sesi sebelumnya; tidak tercantum sebagai output mentah di 13 laporan yang dibaca. | **tidak terverifikasi** — angka tidak boleh dipakai sebagai bukti gate. |
| “Panas menyebabkan kegagalan G4” | Kesimpulan yang mungkin dari korelasi suhu. | **tidak terverifikasi** — run-1 dingin juga gagal; tidak ada pembanding berhasil. |
| “Latensi/timeout adalah penyebab kegagalan” | Asosiasi `cancel task` ~30 detik. | **tidak terverifikasi** — run gagal tidak punya `total time`; hanya proxy launch→cancel. |
| “Kapasitas perangkat tidak cukup” | Dugaan dari variasi latensi. | **tidak terverifikasi/tidak didukung** — output menunjukkan kapasitas memadai pada snapshot. |
| “Deadlock `CooldownManager`” | Dugaan dari `threading.Lock()`. | **tidak terverifikasi** — laporan menyatakan tidak terbukti pada jalur yang diperiksa. |
| Status **G1 PASS** dan **G6 PASS** | Penilaian laporan verifikasi tahap. | **tidak terverifikasi independen** — belum ada audit ulang seluruh laporan. |
| “Suhu seluruh perangkat” | Sampling hanya 4 zona pertama; cold start membaca 8 zona pertama lalu semua zona di sampler. | **tidak terbaca seluruhnya** — beberapa zona bernilai 0/outlier. |
| `pcpu` sebagai beban saat kegagalan | `ps %CPU` adalah rata-rata seumur proses. | **tidak terverifikasi sebagai utilisasi instan** — snapshot tidak tepat pada detik gagal. |
| `total time` run gagal | Tidak ada baris `total time` untuk task yang dibatalkan. | **tidak terbaca** — durasi launch→cancel hanyalah proxy. |
| Frekuensi CPU/governor/status throttle | Tidak ada pembacaan `scaling_cur_freq`/`cpuinfo_max_freq`. | **tidak terbaca**. |
| `thermal_zone21 = 130048` dan zona `0` | Sensor `usb-conn-therm` dan `zeroc`. | **tidak terbaca/tidak dapat ditafsirkan** — bukan suhu CPU; nilai 0 bukan 0 °C. |
| Interval sampler “2 detik” | Skrip memakai `sleep 2`, tetapi siklus `ps` + pembacaan zona menambah waktu. | **tidak tepat 2 detik** — interval efektif sekitar 2–5 detik; lonjakan singkat bisa terlewat. |

---

## 6. Kesimpulan jujur

**Proyek belum selesai.**

Yang sudah terbukti dan dapat dipertahankan:

- Pemetaan `authentication_failure` diperbaiki dan diverifikasi dengan output sebelum/sesudah, termasuk test regresi baru; baseline JSON Schema tidak rusak.
- Perilaku `AMBIGUOUS_EXECUTION` dan `RLock` dipertahankan, dengan `47 passed` dan diff yang bersih terhadap backup `sesi-ambiguous`.
- Suite yang dijalankan lulus: `464 passed, 2 deselected, 31 subtests passed`, `pytest_rc=0`.
- G3 loopback lulus pada prompt sintetis: 9/9 HTTP 200, skema `final` dan `oneOf` valid.
- Lokasi timeout berhasil dipetakan: default 30 detik di `runtime/config.py:21`, override environment di `:57`, dipakai provider di `local_llm.py:131` dan `freellmapi.py:92`.
- Baseline kapasitas/termal terbaca: 8 CPU, RAM tersedia 2,22 GiB, model 409 MiB, RSS 372 MiB, suhu CPU 49,6–53,5 °C, cooling state 0.

Yang masih menghalangi penyelesaian:

1. **G4 masih FAIL** dan intermiten: 3/15 run gagal pada uji varians, 0/3 pada sampling, 0/3 pada cold start. Belum ada sesi 3/3 `completed`.
2. **G2 belum penuh** karena dua test `resume()` NOT_RUN; keputusan owner diperlukan untuk menutup atau mengecualikannya secara formal.
3. **G5 belum dijalankan**; tidak ada bukti security regression baru.
4. **Penyebab kegagalan belum terbukti**: panas, latensi, kapasitas, dan deadlock semuanya belum memiliki bukti sebab-akibat yang cukup.
5. **Cold start belum menguji hipotesis panas secara bersih** karena suhu sudah naik kembali sebelum run-1 dimulai.
6. **Kontrak formal `AMBIGUOUS_EXECUTION`** masih perlu dikonfirmasi sebagai dokumen, meskipun perilaku kode dan test sudah konsisten.

Yang masih diperlukan sebelum proyek dapat dinyatakan selesai:

- Keputusan owner tentang status G4 (FAIL final atau triase) dan kebijakan timeout.
- Instrumentasi G4 untuk mencatat waktu per run, CPU/suhu saat run, dan pemetaan task server.
- Uji terkontrol yang memisahkan timeout, panas, dan beban CPU; jika hipotesis panas dilanjutkan, G4 harus dijalankan segera setelah pembacaan dingin.
- Keputusan formal untuk dua test `resume()` agar G2 dapat ditutup.
- Pelaksanaan G5 dengan lingkup dan perintah yang disetujui.
- Dokumen kontrak `AMBIGUOUS_EXECUTION` yang disetujui owner.

**Tidak ada gate yang boleh dinaikkan menjadi PASS berdasarkan laporan ini.** G4 tetap FAIL; G2 tetap PARSIAL; G5 tetap NOT_RUN.
