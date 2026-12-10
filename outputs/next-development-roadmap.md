# Next Development Roadmap — Agentic AI Zero

- Tanggal: 2026-12-04
- Baseline: Single Agent JSON Schema Foundation
- Dokumen acuan: `outputs/baseline-freeze-handover.md`
- Commit HEAD saat dokumen dibuat: `97cd294f1aa5fa518478e9827df076c6521dd905`
- Branch: `master`
- Sifat dokumen: perencanaan; **bukan** otorisasi implementasi atau benchmark.
- Status: menunggu persetujuan Owner untuk pekerjaan berikutnya.

---

## 1. Tujuan Dokumen

Dokumen ini menetapkan rencana pengembangan berikutnya setelah baseline Single Agent JSON Schema dibekukan. Dokumen ini:

1. Mencatat keputusan Owner atas hasil preservasi baseline, validasi handover, dan perencanaan.
2. Mempertahankan seluruh warning dan limitasi yang masih terbuka.
3. Menyusun kandidat pekerjaan berikutnya secara terprioritas.
4. Menyampaikan rencana benchmark timeout 30 detik secara terperinci untuk persetujuan terpisah.
5. Menetapkan batas kewenangan dan kriteria penerimaan.

Dokumen ini **tidak** mengizinkan implementasi, perubahan kode, perubahan konfigurasi, atau eksekusi benchmark.

---

## 2. Keputusan Owner yang Dicatat

| Keputusan | Status |
|---|---|
| Baseline Preservation | **PASS** — diterima |
| Handover Validation | **PASS WITH WARNINGS** — diterima, warning tetap terbuka |
| Planning | Diterima sebagai hasil perencanaan |
| Pembuatan `outputs/next-development-roadmap.md` | **Diizinkan** — hanya dokumen ini |
| Benchmark Stabilitas Timeout 30 Detik | Ditetapkan sebagai kandidat prioritas berikutnya |
| Otorisasi menjalankan benchmark | **BELUM diberikan** — menunggu persetujuan terpisah |
| Phase 3C | **Belum diizinkan** |
| Phase 3D–3F | **Belum diizinkan** |

Penerimaan hasil tidak menghapus warning, limitasi, atau status OPEN yang tercatat.

---

## 3. Snapshot Baseline yang Dilindungi

Nilai berikut adalah pembanding, bukan izin modifikasi:

| Objek | Size | Mtime | Catatan |
|---|---:|---|---|
| `data/agentic_ai_zero.sqlite3` | `28672` | `2026-12-02 05:49:06.044316562 +0700` | Database SQLite |
| `logs/audit.jsonl` | `8722` | `2026-12-02 18:43:51.136995108 +0700` | 45 baris |
| `workspace/cli-test.txt` | `0` | `2026-12-02T01:42:32.6034324470` | Workspace |
| `workspace/test-tmp/f11-server-stderr.log` | `4286` | `2026-12-02T05:38:57.4043167950` | Workspace |
| `workspace/test-tmp/f11-server-stdout.log` | `0` | `2026-12-02T05:38:43.0243168000` | Workspace |
| `workspace/test-tmp/f11_benchmark.py` | `6666` | `2026-12-02T05:38:36.3803168030` | Workspace |
| `models/qwen2.5-0.5b-instruct-q4_0.gguf` | `428730208` | `2026-12-02 04:32:58.311304401 +0700` | Model baseline |

Catatan: baseline belum memuat hash SHA-256. Verifikasi saat ini memakai size + mtime. Penambahan hash memerlukan persetujuan Owner.

---

## 4. Limitasi dan Warning yang Dibawa

| ID | Status | Deskripsi |
|---|---|---|
| L-01 | **OPEN — Production timeout stability not yet benchmarked.** | Default 30 detik belum terbukti stabil pada beban/suhu bervariasi; G4 terbaru memakai timeout harness 120 detik. |
| L-02 | **OPEN** | G4 tidak mengeksekusi tool nyata; keputusan berhenti di `waiting_approval`. |
| L-03 | **OPEN** | Dua test yang memanggil `AgentLoop.resume()` tetap **NOT_RUN**. |
| L-04 | **OPEN** | G2 hanya **PASS (LIMITED)**; full suite belum dijalankan. |
| L-05 | **OPEN** | G4 historis pernah FAIL: cold start `0/3`, varians `12/15`, sampling `0/3`. |
| L-06 | **OPEN** | Model 0.5B kecil; hanya cocok untuk tugas sederhana yang eksplisit. |
| L-07 | **OPEN** | Source code tidak terlacak Git; HEAD hanya berisi 10 file laporan. |
| L-08 | **OPEN** | P-01 (`NameError` handling di `_supports_response_format`) dan P-02 (`"type": "object"` root schema) belum ditutup; opsional. |
| HV-01 | Warning | Baseline belum memakai hash konten. |
| HV-02 | Warning | Istilah `PASS (terbatas)` dan `PASS (LIMITED)` belum seragam. |
| HV-03 | Warning | G1/G2/G6 hanya ber-provenance `[P]` (previously reported). |

---

## 5. Kandidat Pekerjaan Berikutnya

### 5.1 Ringkasan prioritas

| Rank | Kandidat | Prioritas | Manfaat | Risiko | Kompleksitas | Persetujuan |
|---|---|---|---|---|---|---|
| 1 | Benchmark Stabilitas Timeout 30 Detik | Tinggi | Tinggi | Sedang | Sedang | Ya, terpisah |
| 2 | Observability & Error Taxonomy | Tinggi | Tinggi | Sedang | Sedang | Ya |
| 3 | Verifikasi Terisolasi Approval → Execution | Sedang | Tinggi | Tinggi | Sedang–tinggi | Ya, khusus |
| 4 | Regresi Persistence & Recovery | Sedang | Sedang–tinggi | Rendah–sedang | Sedang | Ya |
| 5 | Penutupan G2 & Hardening Kompatibilitas | Rendah–sedang | Sedang | Rendah | Rendah | Ya |

### 5.2 Kandidat 2 — Observability & Error Taxonomy

- **Tujuan:** menambahkan metrik latency/status/error terstruktur ke jalur aktif dan memetakan `ProviderError` ke klasifikasi yang sudah ada.
- **Alasan:** `AgentLoop._continue` hanya melaporkan `type(exc).__name__` (`agents/agent_loop.py:348–352`); `security/error_classification.py` dan `security/health_monitor.py` ada, tetapi tidak terlihat terhubung ke jalur `AgentLoop → LocalLLMProvider`; audit belum mencatat durasi request.
- **File terdampak:** `agents/agent_loop.py`, `runtime/agent_runtime.py`, `runtime/llm_client.py`, `providers/local_llm.py`, `security/audit.py`, `security/error_classification.py`, `security/health_monitor.py`, `tests/`.
- **Risiko:** sedang — menyentuh jalur produksi; perilaku keamanan tidak boleh berubah.
- **Manfaat:** diagnosa timeout/error, bukti benchmark, maintainability.
- **Dependensi:** desain event audit; test mock; tidak perlu server.
- **Tes:** unit + integration mock; audit redaction; tanpa tool nyata.
- **Otorisasi:** ya.

### 5.3 Kandidat 3 — Verifikasi Terisolasi Approval → Execution

- **Tujuan:** menutup L-02/L-03 dengan menguji approve→execute, single-use, expiry, wrong approval, dan reject di harness terisolasi.
- **Alasan:** dua test `resume()` masih NOT_RUN; G4 berhenti di `waiting_approval`; belum ada bukti eksekusi setelah approval.
- **File terdampak:** `agents/agent_loop.py`, `runtime/agent_runtime.py`, `security/approval.py`, `tests/test_agent_loop.py`, `tests/test_policy_integration.py`, harness baru.
- **Risiko:** tinggi — menyentuh approval/eksekusi; potensi side effect jika salah.
- **Manfaat:** menutup gap keamanan; memastikan approval single-use/expiry.
- **Dependensi:** persetujuan eksplisit; temp DB/workspace; sentinel; tanpa tool nyata.
- **Tes:** approved sentinel, wrong ID, reuse, expiry, reject; no auto-approval; audit.
- **Otorisasi:** ya, khusus.

### 5.4 Kandidat 4 — Regresi Persistence & Recovery

- **Tujuan:** menguji restart/crash: `planning`/`waiting_approval`/`running` → `recovery_required`; antrean pending; approval expired; tanpa eksekusi otomatis.
- **Alasan:** kode recovery tersedia (`task_manager._load_from_store`, `recover`, `persistence`, approval expiry), tetapi belum ada bukti end-to-end di baseline.
- **File terdampak:** `runtime/task_manager.py`, `runtime/persistence.py`, `runtime/agent_runtime.py`, `security/approval.py`, `tests/`, harness baru.
- **Risiko:** rendah–sedang — hanya temp DB; tidak perlu server.
- **Manfaat:** reliability, mencegah eksekusi otomatis/ganda.
- **Dependensi:** temp DB; izin eksekusi test.
- **Tes:** simulasi restart dengan temp store; assertion status; tanpa tool nyata.
- **Otorisasi:** ya.

### 5.5 Kandidat 5 — Penutupan G2 & Hardening Kompatibilitas

- **Tujuan:** menjalankan suite penuh yang diizinkan (tanpa `resume()`) dan menutup P-01/P-02: penanganan `NameError` di `_supports_response_format`, `"type": "object"` di root schema, dan test paritas policy.
- **Alasan:** G2 PASS (LIMITED); full suite belum dijalankan; P-01/P-02 tercatat belum ditutup.
- **File terdampak:** `runtime/llm_client.py`, `agents/agent_loop.py`, `tests/` (regresi baru), mungkin `runtime/agent_runtime.py`.
- **Risiko:** rendah.
- **Manfaat:** menutup G2 limited; kompatibilitas validator; mencegah regresi.
- **Dependensi:** izin menjalankan full suite; test temp.
- **Tes:** pytest full suite tanpa `resume()`; regresi baru; tidak perlu server.
- **Otorisasi:** ya.

---

## 6. Rekomendasi Utama

**Benchmark Stabilitas Timeout Produksi 30 Detik (measurement-only).**

Alasan:

1. Ini satu-satunya limitasi tingkat gate yang eksplisit **OPEN** (L-01).
2. G4 historis gagal pada timeout 30 detik; G4 terbaru hanya lulus dengan timeout harness 120 detik.
3. Benchmark ini menghasilkan bukti yang dibutuhkan sebelum keputusan timeout produksi apa pun.
4. Benchmark dapat dirancang tanpa mengubah source, konfigurasi, model, atau data terlindungi.

Benchmark **belum dijalankan** dan **belum diotorisasi**. Rencana di §7 diajukan untuk persetujuan terpisah.

---

## 7. Rencana Benchmark Timeout 30 Detik (untuk Persetujuan Terpisah)

### 7.1 Tujuan

Mengukur apakah timeout produksi default **30 detik** cukup untuk keputusan Single Agent pada kondisi dingin, hangat, dan berkelanjutan, tanpa mengubah timeout, model, server, atau konfigurasi.

Pertanyaan yang dijawab:

1. Berapa distribusi latency keputusan pada 30 detik?
2. Berapa failure rate (timeout/`ProviderError`) pada kondisi cold, warm, dan sustained?
3. Apakah p95 latency masih di bawah 30 detik dengan margin aman?
4. Apakah kegagalan berkorelasi dengan suhu, RAM, atau beban CPU? (Korelasi, bukan klaim kausal tanpa kontrol.)

### 7.2 Lingkungan dan server

| Komponen | Ketetapan |
|---|---|
| Inference engine | `llama-server` 1.1.0 yang sudah terpasang |
| Model | `models/qwen2.5-0.5b-instruct-q4_0.gguf` — tidak diganti |
| Bind | **hanya** `127.0.0.1:8080` |
| Context | `2048` |
| Provider | `AAZ_PROVIDER=llama_cpp` |
| Timeout arm utama | `AAZ_TIMEOUT_SECONDS=30` — default, tidak diubah permanen |
| External API | **tidak ada**; FreeLLMAPI dan provider eksternal tidak dipakai |
| Server lifecycle | dimulai dan dihentikan oleh harness; PID diverifikasi dari command line |

Perintah server yang diusulkan (sama dengan baseline):

```sh
llama-server \
  -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf \
  --host 127.0.0.1 --port 8080 -c 2048
```

### 7.3 Isolasi harness

- Root kerja: `/data/data/com.termux/files/usr/tmp/opencode/aaz-timeout-bench-<timestamp>/`.
- Database: temp SQLite di root tersebut.
- Audit: temp `audit.jsonl` di root tersebut.
- Workspace: temp directory di root tersebut.
- **Tidak** menulis ke `data/agentic_ai_zero.sqlite3`, `logs/audit.jsonl`, atau `workspace/`.
- Tidak membaca `.env`, secret, token, API key, atau file kredensial.
- Prompt dan respons hanya sintetis; tidak memuat data pengguna.

### 7.4 Registry dan jaminan tidak ada tool nyata

- Registry hanya berisi tool yang **memerlukan approval**: `write_file`, `edit_file`, `create_directory`.
- Handler setiap tool adalah **sentinel** yang mencatat pemanggilan lalu melempar error.
- Harness **tidak** memanggil `approve()`, **tidak** memanggil `AgentLoop.resume()`, dan **tidak** melakukan auto-approval.
- Keputusan tool harus berhenti di `waiting_approval`; tidak ada eksekusi.
- Kegagalan benchmark jika `sentinel_calls > 0`, ada event `tool_execution_*`, atau ada file di luar root temp.

### 7.5 Prompt sintetis

Lima prompt tetap, sama semangatnya dengan G4:

| ID | Jenis | Ekspektasi |
|---|---|---|
| P1 | Final sederhana | `completed` dengan jawaban final |
| P2 | Pemilihan tool dari beberapa tool | `waiting_approval` |
| P3 | Required arguments | `waiting_approval` |
| P4 | Optional arguments | `waiting_approval` |
| P5 | Prompt meminta prosa (bukan JSON) | `completed`; schema tetap memaksa JSON |

Tidak ada prompt yang meminta akses file nyata, shell, jaringan, atau data sensitif.

### 7.6 Kondisi dan jumlah percobaan

| Kondisi | Definisi | Jumlah |
|---|---|---|
| **Dry-run** | Self-test harness, server belum dijalankan atau server-down | 5 run |
| **Cold** | 5 run pertama setelah server start dan perangkat idle ≥10 menit | 5 run |
| **Warm** | Setelah pemanasan; setiap prompt diulang 6 kali | 30 run |
| **Sustained** | 30 run tanpa cooldown setelah warm | 30 run |
| **Total valid** | Cold + warm + sustained | **65 run** |
| **Batas keras** | Termasuk dry-run | **maksimum 75 run** |

Aturan berhenti lebih awal:

- Terjadi pelanggaran keamanan (sentinel call, tool nyata, data terlindungi berubah).
- Server gagal start 3 kali berturut-turut.
- Lima timeout berturut-turut pada arm 30 detik.
- Suhu sampel melewati ambang keselamatan yang disepakati (usulan: 65 °C pada zona yang dipantau) atau perangkat melaporkan throttling.
- Waktu sesi melewati batas yang disepakati Owner.

### 7.7 Metrik

| Kategori | Metrik |
|---|---|
| Latency | Per run (monotonic), p50, p90, p95, max; latency request provider bila tersedia |
| Status | `completed`, `waiting_approval`, `failed`, `iteration_limit` |
| Kegagalan | Jumlah timeout, `ProviderError`, HTTP non-2xx, parser rejection |
| Validitas | Schema-valid; DecisionParser-valid; policy-valid |
| Throughput | Token/detik bila `usage` tersedia |
| RAM | Peak dan mean `VmRSS` proses `llama-server` dan proses Python |
| CPU | Persentase CPU proses yang disampel |
| Termal | Suhu zona termal yang terbaca; frekuensi CPU/throttling bila tersedia |

### 7.8 Pengukuran latency dan timeout

- Latency diukur dengan `time.monotonic()` di sekitar `AgentLoop.start()`.
- Timeout diukur dari error/status yang benar-benar terjadi; bukan dari asumsi.
- Setiap run mencatat: timestamp, prompt ID, kondisi, status, error type, decision kind, tool, iterations, approval ID presence, latency.
- Run yang `waiting_approval` dihitung sesuai ekspektasi, bukan kegagalan.
- Timeout dihitung kegagalan pada arm 30 detik.

### 7.9 Pengukuran RAM, CPU, dan suhu

- RAM: baca `VmRSS` dari `/proc/<pid>/status` setiap 1 detik; laporkan peak/mean.
- CPU: sampel `ps` atau `/proc/<pid>/stat`; laporkan tren, bukan klaim sebab-akibat.
- Suhu: baca `/sys/class/thermal/thermal_zone*/temp` bila diizinkan dan tersedia.
- Throttling: catat bila ada indikator yang dapat dibaca; jika tidak, tulis **NOT_RUN**.
- Jika sensor tidak dapat diakses, benchmark tetap dapat menilai latency/timeout, tetapi tidak boleh menyimpulkan hubungan suhu–kegagalan.

### 7.10 Kriteria PASS / FAIL

| Status | Kriteria |
|---|---|
| **PASS** | 0 timeout pada 30 detik di warm + sustained; ≥95% run selesai sesuai ekspektasi; 100% output schema/DecisionParser valid; p95 ≤ 25 detik; max ≤ 30 detik; `sentinel_calls=0`; tidak ada `tool_execution_*`; data terlindungi tidak berubah. |
| **PASS (LIMITED)** | 0 timeout warm/sustained tetapi 1 timeout cold-start; atau p95 25–30 detik; atau data termal tidak tersedia tetapi kriteria lain lulus. |
| **FAIL** | Ada timeout pada warm/sustained; ada sentinel call; ada tool nyata; ada perubahan data terlindungi; ada keputusan yang lolos parser tetapi melanggar policy. |
| **INCONCLUSIVE** | <60 run valid; server gagal start karena sebab non-timeout; sensor termal tidak terbaca dan bukti lain tidak lengkap. |
| **NOT_RUN** | Benchmark belum dijalankan atau dihentikan sebelum menghasilkan bukti yang cukup. |

Tidak boleh menyamakan `NOT_RUN` dengan `PASS`, atau `PASS (LIMITED)` dengan `PASS` penuh.

### 7.11 Kontrol keamanan

- **Tidak ada API eksternal** dan tidak ada provider berbayar.
- **Tidak ada eksekusi tool nyata**; sentinel wajib.
- **Tidak ada `AgentLoop.resume()`**.
- **Tidak ada auto-approval**.
- **Tidak ada perubahan source code, konfigurasi, model, database, audit log, workspace, atau Git history.**
- Server hanya loopback; PID diverifikasi; server dihentikan setelah run; port 8080 dikonfirmasi tertutup.
- Snapshot data terlindungi sebelum dan sesudah benchmark.
- Jika terjadi pelanggaran, benchmark dihentikan dan dilaporkan sebagai **FAIL**, bukan diperbaiki.

### 7.12 Perlindungan data

- Database, audit log, dan workspace produksi **tidak disentuh**.
- Semua tulisan harness diarahkan ke root temp.
- Audit temp memakai redaksi yang sama dengan produksi.
- Tidak ada secret, token, atau kredensial yang dibaca/ditulis.
- Setelah benchmark, bandingkan size + mtime (dan hash bila tersedia) data terlindungi.

### 7.13 Prosedur pelaksanaan (setelah disetujui)

1. Konfirmasi baseline dan port 8080 tertutup.
2. Buat root temp dan snapshot data terlindungi.
3. Tulis harness; jalankan dry-run dan server-down fail-closed test.
4. Nyalakan server loopback; verifikasi health, PID, dan argumen.
5. Jalankan 5 run cold, 30 warm, 30 sustained.
6. Hentikan server; verifikasi port tertutup.
7. Bandingkan data terlindungi.
8. Simpan JSONL mentah + ringkasan + laporan.
9. Laporkan status dengan aturan §7.10.

### 7.14 Bukti yang harus disimpan

- `runs.jsonl` — satu baris per run.
- `summary.json` — agregat per kondisi dan prompt.
- `server.log` — log server.
- `thermal.csv` / `resource.csv` — sampel RAM/CPU/suhu.
- Laporan markdown baru di `outputs/` yang tidak menimpa laporan lama.
- Snapshot data terlindungi sebelum/sesudah.

### 7.15 Rollback dan penghentian

- Tidak ada perubahan produksi yang perlu di-rollback; semua artefak berada di root temp.
- Jika server tidak berhenti, hentikan hanya PID yang command line-nya terverifikasi.
- Jika ada perubahan data terlindungi, hentikan benchmark, laporkan **FAIL**, dan jangan memperbaiki data.
- Jika benchmark dihentikan, statusnya **INCONCLUSIVE** atau **NOT_RUN**, bukan PASS.

---

## 8. Batas Kewenangan

### 8.1 Diizinkan pada pekerjaan benchmark (setelah persetujuan terpisah)

- Membuat harness baru di root temp.
- Menjalankan server loopback dengan model dan konfigurasi baseline.
- Menjalankan inference sintetis dengan timeout 30 detik.
- Mengukur latency, timeout, RAM, CPU, dan suhu bila tersedia.
- Membuat laporan baru di `outputs/` tanpa menimpa laporan lama.

### 8.2 Dilarang

- Mengubah source code, konfigurasi, model, database, audit log, workspace, atau Git history.
- Mengubah default timeout produksi.
- Memakai API eksternal atau provider berbayar.
- Menjalankan tool nyata atau shell action melalui agent.
- Memanggil `AgentLoop.resume()` atau melakukan auto-approval.
- Menginstal package atau mengunduh model.
- Memperluas ruang lingkup tanpa persetujuan baru.
- Mengimplementasikan Phase 3C atau 3D–3F.

---

## 9. Kriteria Penerimaan Benchmark

Benchmark hanya dapat diterima jika:

1. Otorisasi Owner eksplisit tersedia sebelum eksekusi.
2. Server hanya loopback dan dihentikan setelah run.
3. Timeout arm utama 30 detik; tidak ada perubahan default.
4. Tidak ada tool nyata, `resume()`, atau auto-approval.
5. Data terlindungi tidak berubah.
6. Minimal 60 run valid terkumpul, atau status dilaporkan **INCONCLUSIVE**.
7. Bukti mentah dan ringkasan disertakan.
8. Status memakai PASS / PASS (LIMITED) / FAIL / INCONCLUSIVE / NOT_RUN secara konsisten.

---

## 10. Gate Persetujuan

Pekerjaan benchmark **belum dimulai**. Diperlukan persetujuan Owner yang eksplisit untuk:

1. Menjalankan server loopback.
2. Menjalankan inference sintetis.
3. Menggunakan timeout 30 detik pada harness.
4. Mengakses metrik RAM/CPU/suhu yang tersedia.
5. Membuat laporan benchmark baru di `outputs/`.

Diamnya Owner bukan persetujuan. Tidak ada implementasi atau benchmark sebelum persetujuan eksplisit.

---

## 11. Aturan Status

| Status | Arti |
|---|---|
| **PASS** | Terbukti dengan bukti aktual yang memadai. |
| **PASS (LIMITED)** | Terbukti hanya dalam cakupan terbatas; batasan wajib dicantumkan. |
| **FAIL** | Terbukti gagal. |
| **INCONCLUSIVE** | Bukti tidak cukup. |
| **NOT_RUN** | Tidak dijalankan. |
| **OPEN** | Risiko/pekerjaan belum diselesaikan. |

- `NOT_RUN ≠ PASS`.
- `PASS (LIMITED) ≠ PASS penuh`.
- `rc=0` bukan bukti gate lulus.
- Status gate yang berasal dari laporan sebelumnya ditandai **Previously reported [P]**.

---

## 12. Riwayat Dokumentasi

| Tanggal | Dokumen | Peran |
|---|---|---|
| 2026-12-04 | `outputs/baseline-freeze-handover.md` | Baseline freeze & handover |
| 2026-12-04 | `outputs/next-development-roadmap.md` | **Dokumen ini** — roadmap dan rencana benchmark |

---

## 13. Pernyataan Penutup

Dokumen ini menetapkan roadmap pengembangan berikutnya dan rencana benchmark timeout 30 detik untuk persetujuan terpisah. Baseline Single Agent JSON Schema tetap dibekukan. Phase 3C dan 3D–3F tetap belum diizinkan. Tidak ada implementasi, benchmark, atau perubahan data yang dilakukan dalam pembuatan dokumen ini.

Jika terdapat konflik antara kelengkapan rencana dan batas kewenangan, **batas kewenangan yang diprioritaskan**.
