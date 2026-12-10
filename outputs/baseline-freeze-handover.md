# Baseline Freeze & Handover — Agentic AI Zero

## 0. Identitas Baseline

| Item | Nilai |
|---|---|
| Nama proyek | Agentic AI Zero |
| Lokasi | `~/agentic-ai-zero` (`/data/data/com.termux/files/home/agentic-ai-zero`) |
| Fondasi yang dibekukan | Single Agent dengan JSON Schema constrained generation |
| Versi baseline | Baseline dokumentasi, 2026-12-04 |
| Model baseline | `models/qwen2.5-0.5b-instruct-q4_0.gguf` (Q4_0) |
| Endpoint lokal | `http://127.0.0.1:8080` (loopback) |
| Context size | 2048 token |
| Runtime | Android / Termux ARM64, Python 3.14.10 |
| Inference engine | `llama-server` 1.1.0 |
| Persistence | SQLite (`data/agentic_ai_zero.sqlite3`) |
| Audit trail | JSONL (`logs/audit.jsonl`) |
| Branch Git | `master` |
| Commit HEAD | `97cd294f1aa5fa518478e9827df076c6521dd905` |
| Tanggal dokumen | 2026-12-04 |
| Sifat pekerjaan | Dokumentasi dan pemeriksaan **read-only** |

Dokumen ini dibuat tanpa menjalankan ulang pengujian G1–G6, tanpa menyalakan server, tanpa `AgentLoop.resume()`, tanpa tool nyata, dan tanpa perubahan source code, konfigurasi, database, audit log, workspace, model, package, atau Git history.

---

## 1. Tujuan Dokumen

Dokumen ini adalah acuan teknis resmi (handover) untuk pekerjaan berikutnya oleh Claude, OpenCode, Codex, atau implementer lain. Tujuannya:

1. Menjaga kondisi baseline yang sudah diverifikasi.
2. Mencatat bukti teknis secara akurat beserta sumbernya.
3. Membedakan bukti yang benar-benar diperiksa pada pekerjaan ini dari klaim laporan sebelumnya.
4. Mendokumentasikan batasan dan risiko yang belum terselesaikan.
5. Mencegah perubahan tidak sah pada fondasi proyek.
6. Menetapkan batas kewenangan implementer berikutnya.

Dokumen ini **bukan** izin implementasi. Dokumen ini **bukan** pengganti laporan audit, dan tidak menaikkan status gate mana pun.

---

## 2. Ringkasan Arsitektur

Agentic AI Zero adalah sistem agent tunggal (Single Agent) yang memakai JSON Schema constrained generation untuk memaksa keluaran model menjadi keputusan terstruktur. Lapisan utamanya:

```text
User / CLI
  → AgentLoop
    → AgentRuntime
      → LLMClient
        → LocalLLMProvider
          → llama-server (loopback 127.0.0.1:8080)
            → Qwen 2.5 0.5B Instruct Q4_0
      → DecisionParser
        → PolicyEngine
          → ToolRegistry / tools/filesystem.py
            → workspace
  → ApprovalManager
  → TaskManager / PersistenceStore (SQLite)
  → Audit (JSONL)
```

Prinsip desain yang harus dipertahankan:

- **Constrained generation**: schema JSON dikirim ke `llama-server` agar model menghasilkan struktur yang valid.
- **Validasi independen**: `DecisionParser` dan `PolicyEngine` tetap menjadi lapisan keamanan independen. Keberhasilan schema **tidak** berarti izin eksekusi.
- **Fail-closed**: JSON valid tetapi tool tidak dikenal, tanpa policy, argumen berlebih, tipe salah, atau required hilang harus ditolak.
- **Approval gate**: tindakan yang memerlukan persetujuan berhenti di `waiting_approval`; tidak ada auto-approval.
- **Audit trail**: keputusan dan permintaan approval dicatat; data sensitif diredaksi.

---

## 3. Lingkungan Teknis

Diperiksa read-only pada 2026-12-04:

| Komponen | Nilai aktual |
|---|---|
| OS / platform | Android / Termux, ARM64 (`aarch64`) |
| Python | `Python 3.14.10`, `/data/data/com.termux/files/usr/bin/python` |
| llama.cpp | `llama-server` `version: 1.1.0 (build 0, commit unknown)`, `built with Clang 21.0.0 for Android aarch64` |
| Model baseline | `qwen2.5-0.5b-instruct-q4_0.gguf`, size `428730208` byte, mtime `2026-12-02 04:32:58.311304401 +0700` |
| Endpoint default | `http://127.0.0.1:8080` (`runtime/config.py:20`) |
| Context size | 2048 |
| Timeout default produksi | `30` detik (`runtime/config.py:21`) |
| `max_iterations` default | `5` (`runtime/config.py:22`) |
| Workspace default | `PROJECT_ROOT / "workspace"` (`runtime/config.py:24`) |
| Database default | `PROJECT_ROOT / "data" / "agentic_ai_zero.sqlite3"` (`runtime/config.py:25`) |
| Port 8080 saat pemeriksaan | **tertutup** — `health_http=000`, tidak ada proses `llama-server` |

Catatan: server **tidak** dinyalakan untuk pekerjaan dokumentasi ini. Kondisi port tertutup hanya dicatat sebagai kondisi runtime saat pemeriksaan.

---

## 4. Daftar Modul Utama

Struktur tingkat atas proyek (read-only, 2026-12-04):

```text
agents/      runtime/     providers/   security/
tools/       router/      tests/       docs/
data/        logs/        workspace/   models/
outputs/     memory/      integration-test/  backup-json-schema/
.opencode/   .crush/      .pytest_cache/
```

Modul Python utama:

| Direktori | File |
|---|---|
| `agents/` | `agent_loop.py`, `contracts.py`, `executor.py`, `models.py`, `orchestrator.py`, `planner.py`, `researcher.py`, `reviewer.py`, `verifier.py`, `__init__.py` |
| `runtime/` | `agent_runtime.py`, `cancellation.py`, `cli.py`, `config.py`, `llm_client.py`, `persistence.py`, `task_manager.py`, `tool_registry.py`, `__init__.py` |
| `providers/` | `factory.py`, `freellmapi.py`, `local_llm.py`, `registry.py`, `__init__.py` |
| `security/` | `approval.py`, `audit.py`, `decision_parser.py`, `error_classification.py`, `health_monitor.py`, `json_parser.py`, `path_guard.py`, `policy.py`, `quota_tracker.py`, `redaction.py`, `__init__.py` |
| `tools/` | `filesystem.py`, `__init__.py` |
| `router/` | `circuit_breaker.py`, `cooldown_manager.py`, `retry_controller.py`, `smart_router.py`, `__init__.py` |
| `tests/` | 41 file `test_*.py` |

Dokumentasi yang tersedia di `docs/`: `architecture.md`, `development-roadmap.md`, `f11-architecture.md`, `f11-operations.md`, `f11-security.md`, `f11-testing.md`, `security.md`, `usage.md`. Terdapat juga `AGENTS.md` (10.798 byte).

---

## 5. Rantai Integrasi

Rantai produksi yang menjadi objek baseline:

```text
AgentLoop
  → AgentRuntime
    → LLMClient
      → LocalLLMProvider
        → llama-server (http://127.0.0.1:8080/v1/chat/completions)
          → Qwen 2.5 0.5B Instruct Q4_0
  → DecisionParser
    → PolicyEngine
```

Kontrak penting:

- `AgentLoop` menyusun schema keputusan (`oneOf` final / tool+arguments) dan hanya mendaftarkan tool yang ada di registry.
- `AgentRuntime` menjembatani keputusan model ke penyiapan aksi dan eksekusi yang dijaga approval.
- `LLMClient` meneruskan `response_format` bila provider mendukung.
- `LocalLLMProvider` hanya boleh menghubungi endpoint loopback yang dikonfigurasi.
- `DecisionParser` memvalidasi bentuk JSON dan policy secara independen dari model.
- `PolicyEngine` menilai allow / require_approval / deny secara fail-closed.
- Tidak ada jalur yang boleh melewati `DecisionParser`/`PolicyEngine` untuk eksekusi tool.

---

## 6. Status Gate G1–G6

### 6.1 Legenda provenance

| Kode | Arti |
|---|---|
| **[V]** | **Verified in this audit** — benar-benar diperiksa secara read-only pada pekerjaan ini. |
| **[P]** | **Previously reported** — berasal dari laporan sebelumnya; tidak diuji ulang pada pekerjaan ini. |
| **[N]** | **Not verified** — belum ada bukti yang memadai. |

### 6.2 Tabel status

| Gate | Status | Provenance | Dasar |
|---|---|---|---|
| G1 — integrasi dasar / audit kode & dokumen | **PASS** | [P] | Laporan audit sebelumnya menyatakan seluruh file rantai JSON Schema dibaca dan dibandingkan dengan kode aktual. Pekerjaan ini hanya mengonfirmasi keberadaan struktur/modul, bukan mengulang audit kode penuh. |
| G2 — unit / compatibility / integrasi | **PASS (LIMITED)** | [P] | Laporan audit sebelumnya: `99 passed, 2 deselected, 31 subtests passed`; hanya modul dalam ruang lingkup; 2 test `resume()` NOT_RUN. Bukan full suite. |
| G3 — loopback llama-server | **PASS** | [P] | Laporan verifikasi 2026-12-04: 8/8 request HTTP 200; 7 kasus schema-valid; uji adversarial enum dan `additionalProperties: false` terbukti dipaksa. |
| G4 — end-to-end `AgentLoop → … → DecisionParser` | **PASS (LIMITED)** | [P] | Laporan verifikasi 2026-12-04: 3 sesi sukses terarsip (A/B/C); 15/15 keputusan loop valid; 3 keputusan tool berhenti di `waiting_approval`; `sentinel_calls=0`; output malformed/schema-mismatch ditolak parser; timeout harness 120 detik. |
| G5 — security regression | **PASS** | [P] | Laporan verifikasi 2026-12-04: matriks 34/34 PASS; 134 test lulus; 3 test approval-eksekusi dikecualikan; tidak ada auto-approval, eksekusi tool, atau kebocoran secret sintetis. |
| G6 — laporan dengan bukti mentah | **PASS** | [P] | Laporan audit sebelumnya menyatakan laporan memuat perintah dan output mentah. Pekerjaan ini tidak mengaudit ulang seluruh laporan sebagai satu gate. |

### 6.3 Catatan konflik historis (wajib dibaca)

Terdapat dua laporan dengan status G4 yang berbeda:

| Laporan | Tanggal | Status G4 | Konteks |
|---|---|---|---|
| `outputs/claude-progress-summary.md` | 2026-12-03 22:46 | **FAIL** | Merangkum pengujian lama: cold start `0/3`, varians `12/15`, sampling `0/3`, sebelum perbaikan timeout harness. |
| `outputs/claude-g3-g4-g5-verification-report.md` | 2026-12-04 06:23 | **PASS (terbatas)** | Verifikasi terbaru dengan timeout harness 120 detik: 3 sesi sukses konsisten, 15/15 keputusan valid, `sentinel_calls=0`. |

Status yang dipakai dalam dokumen ini adalah **PASS (LIMITED)** dari laporan terbaru, sesuai status verifikasi yang diberikan. Namun:

- Status tersebut **tidak** membuktikan stabilitas pada timeout produksi default 30 detik.
- Status tersebut **tidak** membuktikan eksekusi tool nyata.
- G4 historis pernah FAIL; konflik ini tidak disembunyikan dan harus dibaca bersama §8.

---

## 7. Bukti Verifikasi per Gate

> Semua angka di bagian ini adalah **Previously reported [P]**, bukan hasil pengujian ulang pada pekerjaan dokumentasi ini.

### G1 — Integrasi dasar

- Seluruh file rantai JSON Schema dibaca pada audit sebelumnya.
- Laporan implementasi dan koreksi dibandingkan dengan kode aktual.
- Status: **PASS** (sebelumnya dilaporkan).

### G2 — Unit / compatibility / integrasi

- `99 passed, 2 deselected, 31 subtests passed`.
- Cakupan terbatas pada modul dalam ruang lingkup; full suite tidak dijalankan.
- Dua test yang memanggil `AgentLoop.resume()` berstatus **NOT_RUN** karena larangan owner.
- Status: **PASS (LIMITED)**.

### G3 — Loopback llama-server

- 8/8 request HTTP 200.
- 7 kasus schema-valid (final, `oneOf`, enum, required, optional, `additionalProperties: false`, adversarial enum).
- Kasus tanpa schema menghasilkan prosa (`hallo`), menunjukkan JSON pada kasus lain dihasilkan karena constraint.
- Prompt meminta `BANANA` → output tetap `{"final":"DITERIMA"}` (enum dipatuhi).
- Prompt meminta field `extra` → output hanya `{"final": ...}` (`additionalProperties: false` dipatuhi).
- Status: **PASS**.

### G4 — End-to-end Qwen

- Provider aktual: `providers.local_llm.LocalLLMProvider`, host `127.0.0.1`, port `8080`, path `/v1/chat/completions`, timeout harness `120` detik.
- 3 sesi sukses terarsip (A/B/C), masing-masing konsisten:
  - Final sederhana → `completed` (`2+2=4`).
  - Pemilihan tool → `waiting_approval` (`create_directory`).
  - Required arguments → `waiting_approval` (`write_file`).
  - Optional arguments → `waiting_approval` (`edit_file`, `replace_all: true`).
  - Prompt prosa → `completed`.
  - Output malformed/schema-mismatch → ditolak `DecisionParser`.
- 15/15 keputusan loop valid (5 kasus × 3 sesi).
- `sentinel_calls=0` pada seluruh sesi.
- Audit temp: 10 event per sesi (`7 × llm_request_completed`, `3 × approval_requested`), tanpa `llm_request_failed`.
- Kontrol negatif saat server dimatikan: semua run `failed` dengan `ProviderError`, `sentinel_calls=0` (fail-closed).
- Status: **PASS (LIMITED)** — batas: timeout harness 120 detik, registry sintetis, tanpa eksekusi tool nyata.

### G5 — Security regression

- Matriks eksplisit: **34/34 PASS**, `sentinel_calls=0`.
- Mencakup: valid JSON ≠ izin; unknown tool ditolak; tool tanpa policy ditolak; argumen tambahan/tipe salah/required hilang ditolak; campuran `tool`+`final`, key duplikat, JSON malformed, `NaN`, non-objek, `final` kosong, input >64 KiB ditolak; `final` valid diterima.
- `PolicyEngine`: unknown/tanpa schema/required hilang/argumen tambahan/tipe salah/NUL/ konten kosong/`old_text` kosong → `DENY`; `read_file` valid → `ALLOW`; `write_file` valid → `REQUIRE_APPROVAL`.
- Approval: `prepare` → `waiting_approval`; approval awal tetap `PENDING`; task `WAITING_APPROVAL`; eksekusi tanpa approval ditolak `Tindakan memerlukan persetujuan.`; approval palsu ditolak.
- Tidak ada auto-approval, tidak ada tool nyata dieksekusi, tidak ada kebocoran secret sintetis (`SYNTHETIC_SECRET_ABC123_DO_NOT_LEAK`) pada error policy, error parser, maupun audit.
- Suite: `87 passed + 6 subtests`, `24 passed / 3 deselected`, `23 passed + 25 subtests`.
- Status: **PASS**.

### G6 — Laporan dengan bukti mentah

- Laporan sebelumnya memuat perintah dan output mentah.
- Status: **PASS** untuk laporan yang bersangkutan; bukan audit ulang seluruh laporan.

---

## 8. Limitasi dan Risiko Terbuka

### 8.1 Limitasi utama — WAJIB dipertahankan

| ID | Status | Deskripsi |
|---|---|---|
| L-01 | **OPEN — Production timeout stability not yet benchmarked.** | Timeout produksi default **30 detik** belum dibuktikan stabil pada kondisi beban dan suhu perangkat yang bervariasi. G4 terbaru memakai timeout harness **120 detik**. Status ini tidak boleh diubah menjadi PASS tanpa pengukuran/pengujian baru yang sah dan persetujuan owner. |
| L-02 | **OPEN** | G4 tidak mengeksekusi tool nyata; keputusan tool berhenti di `waiting_approval`. Perilaku eksekusi nyata belum menjadi bagian baseline terverifikasi. |
| L-03 | **OPEN** | Dua test yang memanggil `AgentLoop.resume()` tetap **NOT_RUN** karena larangan owner. |
| L-04 | **OPEN** | G2 hanya `PASS (LIMITED)`: cakupan terbatas, bukan full suite. |
| L-05 | **OPEN** | G4 historis pernah FAIL (cold start `0/3`, varians `12/15`, sampling `0/3`) sebelum perbaikan timeout harness. Stabilitas jangka panjang belum terbukti. |
| L-06 | **OPEN** | Model 0.5B sangat kecil: jawaban literal, tanpa constraint dapat menghasilkan JSON malformed/nama tool acak. Baseline hanya berlaku untuk tugas sederhana yang eksplisit. |
| L-07 | **OPEN** | Git tidak memiliki baseline source code: HEAD hanya berisi 10 file laporan; seluruh source (`agents/`, `runtime/`, `providers/`, `security/`, `tools/`, `router/`, `tests/`) berstatus untracked (`??`). Verifikasi perubahan tidak dapat mengandalkan `git diff` untuk source. |
| L-08 | **OPEN** | Temuan audit sebelumnya yang belum ditutup: `NameError` handling di `_supports_response_format` (P-01) dan `"type": "object"` di root schema (P-02) bersifat opsional, belum blocker. |

### 8.2 Risiko yang harus dijaga

- **R-01 — Pelebaran izin.** Jangan pernah menyimpulkan "JSON valid = boleh dieksekusi". `DecisionParser` dan `PolicyEngine` adalah gerbang independen.
- **R-02 — Auto-approval tidak sengaja.** Jangan menambahkan jalur yang menyetujui otomatis, termasuk pada test.
- **R-03 — Timeout sebagai solusi.** Menaikkan timeout produksi tanpa pengukuran bukan perbaikan yang sah.
- **R-04 — Perubahan data terlindungi.** Database, audit log, dan workspace tidak boleh diubah untuk "memperbaiki" laporan.
- **R-05 — Perluasan ruang lingkup.** Phase 3C dan fase berikutnya belum diizinkan.

---

## 9. Data dan Artefak yang Dilindungi

### 9.1 Snapshot baseline (pembanding, bukan izin modifikasi)

Nilai berikut dicatat saat pemeriksaan read-only 2026-12-04:

| Objek | Size | Mtime | Keterangan |
|---|---:|---|---|
| `data/agentic_ai_zero.sqlite3` | `28672` | `2026-12-02 05:49:06.044316562 +0700` | Database SQLite |
| `logs/audit.jsonl` | `8722` | `2026-12-02 18:43:51.136995108 +0700` | 45 baris |
| `workspace/cli-test.txt` | `0` | `2026-12-02T01:42:32.6034324470` | File workspace |
| `workspace/test-tmp/f11-server-stderr.log` | `4286` | `2026-12-02T05:38:57.4043167950` | File workspace |
| `workspace/test-tmp/f11-server-stdout.log` | `0` | `2026-12-02T05:38:43.0243168000` | File workspace |
| `workspace/test-tmp/f11_benchmark.py` | `6666` | `2026-12-02T05:38:36.3803168030` | File workspace |
| `models/qwen2.5-0.5b-instruct-q4_0.gguf` | `428730208` | `2026-12-02 04:32:58.311304401 +0700` | Model baseline |

### 9.2 Laporan yang menjadi rujukan

| File | Size | Tanggal |
|---|---:|---|
| `outputs/claude-g3-g4-g5-verification-report.md` | `23038` | 2026-12-04 06:23 |
| `outputs/claude-single-agent-json-schema-audit-report.md` | `16508` | 2026-12-03 23:18 |
| `outputs/claude-progress-summary.md` | `18602` | 2026-12-03 22:46 |

Laporan-laporan tersebut **tidak boleh ditimpa**.

### 9.3 Aturan perlindungan data

- Jangan menghapus, me-reset, atau memodifikasi database, audit log, workspace, atau backup.
- Jangan membaca/menampilkan/menyalin secret, token, API key, kredensial, atau file sensitif. Jika pemeriksaan memerlukan akses tersebut, hentikan dan catat **NOT_RUN**.
- Jika pemeriksaan read-only menemukan perbedaan dari snapshot di atas, **dokumentasikan** perbedaannya; jangan memperbaikinya.

---

## 10. Batas Kewenangan Implementer Berikutnya

> **Dokumen ini menetapkan baseline dokumentasi Agentic AI Zero pada fondasi Single Agent JSON Schema.**
>
> **Implementer berikutnya wajib mempertahankan arsitektur, kontrak keamanan, DecisionParser, PolicyEngine, persistence, dan audit trail yang sudah ada.**
>
> **Dokumen ini bukan izin untuk melakukan implementasi fase berikutnya.**
>
> **Phase 3C secara eksplisit belum diizinkan.**
>
> **Perubahan arsitektur, perubahan model, integrasi provider eksternal, eksekusi tool nyata, auto-approval, perubahan konfigurasi sistem, dan perubahan terhadap data terlindungi membutuhkan persetujuan Owner secara terpisah.**
>
> **Jika pekerjaan berikutnya membutuhkan perluasan ruang lingkup, implementer wajib berhenti dan meminta persetujuan terlebih dahulu.**

---

## 11. Daftar Pekerjaan yang Belum Diizinkan

Pekerjaan berikut **belum diizinkan** tanpa persetujuan Owner terpisah:

1. Implementasi Phase 3C, 3D, 3E, 3F, atau fase berikutnya.
2. Perubahan arsitektur Multi-Agent.
3. Perubahan model atau pengunduhan model baru.
4. Integrasi provider eksternal / API berbayar / API eksternal.
5. Mengeksekusi tool nyata atau shell action melalui agent.
6. Auto-approval dalam bentuk apa pun.
7. Memanggil `AgentLoop.resume()`.
8. Melonggarkan `DecisionParser` atau `PolicyEngine`.
9. Mengubah timeout produksi default 30 detik.
10. Mengubah konfigurasi runtime/server (`runtime/config.py`, environment permanen, parameter server).
11. Mengubah database SQLite, audit log, workspace, atau backup.
12. Menghapus file atau direktori proyek.
13. Menginstal package/dependency baru.
14. Mengubah `AGENTS.md` atau instruksi proyek.
15. Operasi Git yang mengubah history: `add`, `commit`, `reset`, `checkout`, `clean`, `rebase`, `tag`.
16. Menimpa laporan yang sudah ada.

---

## 12. Prosedur Sebelum Memulai Pekerjaan Berikutnya

Implementer berikutnya wajib mengikuti urutan ini:

1. **Baca dokumen ini dan laporan rujukan** di §9.2, terutama konflik G4 di §6.3.
2. **Konfirmasi kondisi Git**: branch, HEAD, dan status (`git status --porcelain`). Catat jumlah untracked. Jangan melakukan operasi yang mengubah history.
3. **Verifikasi data terlindungi** terhadap snapshot §9.1 (size, mtime, jumlah baris audit). Jika berbeda, dokumentasikan; jangan perbaiki.
4. **Pastikan port 8080 tertutup** atau catat kondisi runtime. Jangan menyalakan server tanpa persetujuan Owner.
5. **Minta persetujuan Owner** untuk setiap perluasan ruang lingkup, termasuk menyalakan server, memakai timeout non-default, atau menjalankan test yang memanggil `resume()`.
6. **Gunakan harness terisolasi** (temp DB/audit/workspace) untuk pengujian; jangan menulis ke data produksi.
7. **Jangan menjalankan tool nyata**; gunakan sentinel handler yang gagal jika dieksekusi.
8. **Jalankan test yang relevan** dan simpan output mentah. Jangan mengklaim PASS dari `rc=0` saja.
9. **Bedakan** Verified in this audit / Previously reported / Not verified pada laporan baru.
10. **Berhenti dan minta persetujuan** jika menemukan konflik antara kelengkapan dokumentasi dan batas kewenangan.

---

## 13. Kriteria Penerimaan Perubahan di Masa Mendatang

Setiap perubahan hanya dapat diterima jika:

1. **Ruang lingkup disetujui Owner** secara tertulis dan tidak melampaui baseline ini.
2. **Arsitektur Single Agent JSON Schema dipertahankan**; rantai `AgentLoop → AgentRuntime → LLMClient → LocalLLMProvider → llama-server → DecisionParser` tidak dilewati.
3. **`DecisionParser` dan `PolicyEngine` tidak dilonggarkan**; semua kasus fail-closed tetap ditolak.
4. **Approval gate tetap wajib**; tidak ada auto-approval.
5. **Tidak ada eksekusi tool nyata** kecuali disetujui eksplisit.
6. **Data terlindungi tidak berubah** kecuali disetujui eksplisit; perubahan harus terdokumentasi.
7. **Test regresi lulus** dan bukti mentah disertakan; status gate memakai PASS / PASS (LIMITED) / FAIL / INCONCLUSIVE / NOT_RUN / OPEN secara konsisten.
8. **Tidak ada klaim tanpa bukti**; NOT_RUN tidak boleh disamakan dengan PASS.
9. **Limitasi timeout 30 detik tetap tercatat** sebagai OPEN sampai ada pengukuran baru yang sah.
10. **Laporan baru tidak menimpa laporan lama**.

---

## 14. Aturan Status

Gunakan status berikut secara konsisten:

| Status | Arti |
|---|---|
| **PASS** | Terbukti dengan bukti aktual yang memadai. |
| **PASS (LIMITED)** | Terbukti hanya dalam cakupan terbatas; batasan wajib dicantumkan. |
| **FAIL** | Terbukti gagal. |
| **INCONCLUSIVE** | Bukti tidak cukup untuk menyimpulkan lulus/gagal. |
| **NOT_RUN** | Tidak dijalankan. |
| **OPEN** | Risiko/pekerjaan yang belum diselesaikan. |

Aturan:

- **NOT_RUN ≠ PASS.**
- **PASS (LIMITED) ≠ PASS penuh.**
- Keterbatasan tidak boleh disembunyikan.
- `rc=0` pada skrip bukan bukti gate lulus.
- Status gate pada dokumen ini adalah **Previously reported [P]** kecuali dinyatakan **[V]**.

---

## 15. Riwayat Dokumentasi

| Tanggal | Dokumen | Peran |
|---|---|---|
| 2026-12-03 17:25 | `outputs/claude-g3-loopback-report.md` | Laporan G3 awal |
| 2026-12-03 17:29 | `outputs/claude-g4-e2e-report.md` | Laporan G4 awal |
| 2026-12-03 17:36 | `outputs/claude-g4-e2e-rerun-report.md` | Rerun G4 (timeout) |
| 2026-12-03 21:54 | `outputs/claude-g4-variance-report.md` | Uji varians G4 |
| 2026-12-03 22:21 | `outputs/claude-inference-sampling-report.md` | Uji sampling |
| 2026-12-03 22:46 | `outputs/claude-progress-summary.md` | Ringkasan progres (G4 FAIL historis) |
| 2026-12-03 23:18 | `outputs/claude-single-agent-json-schema-audit-report.md` | Audit independen (G3 NOT_RUN, G4 INCONCLUSIVE) |
| 2026-12-04 06:23 | `outputs/claude-g3-g4-g5-verification-report.md` | Verifikasi G3/G4/G5 terbaru (G4 PASS terbatas) |
| 2026-12-04 | `outputs/baseline-freeze-handover.md` | **Dokumen handover ini** |

---

## 16. Pernyataan Penutup

Dokumen ini menetapkan baseline dokumentasi Agentic AI Zero pada fondasi Single Agent JSON Schema. Baseline ini **siap dijadikan acuan**, dengan catatan:

- G3 dan G5 berstatus **PASS** berdasarkan laporan verifikasi terbaru.
- G4 berstatus **PASS (LIMITED)**; stabilitas pada timeout produksi 30 detik tetap **OPEN**.
- G2 berstatus **PASS (LIMITED)**; dua test `resume()` NOT_RUN.
- Phase 3C dan fase berikutnya **belum diizinkan**.
- Data terlindungi, source code, konfigurasi, database, audit log, workspace, model, dan Git history **tidak diubah** dalam pekerjaan dokumentasi ini.

Jika ada konflik antara kelengkapan dokumentasi dan batas kewenangan, **batas kewenangan yang diprioritaskan**.
