# Agentic AI Zero — Verifikasi G3, G4, G5

- Tanggal: 2026-12-04
- Model: `models/qwen2.5-0.5b-instruct-q4_0.gguf` (Q4_0, hanya model yang sudah tersedia)
- Endpoint: `http://127.0.0.1:8080` (loopback)
- Sifat: verifikasi terotorisasi. Server loopback dikelola sendiri dalam sesi ini, lalu dihentikan kembali. Tidak ada tool nyata yang dieksekusi, tidak ada `AgentLoop.resume()`, tidak ada API eksternal, tidak ada dependency/model baru, tidak ada perubahan kode/konfigurasi/database/workspace.
- Laporan ini **baru**; laporan `outputs/claude-single-agent-json-schema-audit-report.md` tidak ditimpa.

---

## 1. Ringkasan

| Gate | Status | Bukti utama |
|---|---|---|
| G3 — loopback llama-server | **PASS** | 8/8 request HTTP 200; 7 kasus berschema valid; 2 kasus adversarial (enum & `additionalProperties: false`) benar-benar dipaksa sesuai schema oleh server. |
| G4 — end-to-end `AgentLoop → … → DecisionParser` | **PASS (terbatas)** | 3 sesi sukses terarsip (A/B/C), 15/15 keputusan loop valid; 3 keputusan tool berhenti di `waiting_approval`; `sentinel_calls=0`; output Qwen malformed/tidak sesuai schema ditolak `DecisionParser`. |
| G5 — security regression | **PASS** | Matriks 34/34 PASS + 134 test keamanan/regresi lulus, 3 test approval-eksekusi dikecualikan. Tidak ada auto-approval, tidak ada eksekusi tool, tidak ada kebocoran secret sintetis. |

Temuan penting:

1. G3 membuktikan schema **benar-benar diterapkan**, bukan sekadar payload diterima: saat prompt meminta `BANANA`, output tetap `{"final":"DITERIMA"}`; saat prompt meminta field `extra`, output tetap hanya `{"final": ...}`.
2. G4 berhasil end-to-end memakai `LocalLLMProvider` asli (bukan mock). Provider terverifikasi `providers.local_llm.LocalLLMProvider`, host `127.0.0.1`, port `8080`, timeout harness `120` detik.
3. Kegagalan G4 historis berupa timeout 30 detik **tidak terulang** dengan timeout harness 120 detik. Ini bukan bukti bahwa timeout produksi 30 detik cukup stabil di bawah beban; itu keterbatasan yang dicatat di §10 dan §13.
4. Database dan workspace identik sebelum/sesudah (ukuran, mtime, jumlah baris audit).

---

## 2. Kondisi awal

- Laporan audit sebelumnya: G3 `NOT_RUN`, G4 `INCONCLUSIVE`, G5 `PASS (terbatas)`.
- Kode integrasi tidak diubah sejak audit sebelumnya; `runtime/agent_runtime.py` sudah mengimpor `Optional`.
- Model tersedia tanpa unduhan: `models/qwen2.5-0.5b-instruct-q4_0.gguf`, size `428730208` byte, mtime `2026-12-02 04:32:58`.
- `llama-server` tersedia: `/data/data/com.termux/files/usr/bin/llama-server`, `version 1.1.0`, Android aarch64.
- Tidak ada proses `llama-server` berjalan; tidak ada listener port 8080; `curl` health → `http_code=000`. Tidak ada proses yang perlu dihentikan/diganti.
- Snapshot perlindungan awal:
  - `data/agentic_ai_zero.sqlite3` — size `28672`, mtime `2026-12-02 05:49:06.044316562`
  - `logs/audit.jsonl` — size `8722`, mtime `2026-12-02 18:43:51.136995108`, 45 baris
  - `workspace/` — 4 file (`cli-test.txt`, `test-tmp/f11-server-stderr.log`, `test-tmp/f11-server-stdout.log`, `test-tmp/f11_benchmark.py`)
- Persetujuan owner diperoleh untuk menyalakan server loopback dan memakai timeout harness 120 detik. Tidak ada perubahan konfigurasi permanen.

---

## 3. Status server

Server dimulai hanya-loopback dengan perintah:

```sh
cd /data/data/com.termux/files/home/agentic-ai-zero
nohup llama-server \
  -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf \
  --host 127.0.0.1 --port 8080 -c 2048 \
  > /data/data/com.termux/files/usr/tmp/opencode/g3g4verify/llama-server.log 2>&1 &
```

Bukti status:

```text
health: {"status":"ok"}  (healthy_after=6s pada start pertama; 11s pada start kedua)
log:    server_on_li: listening on http://127.0.0.1:8080
log:    n_slots = 4, n_ctx_slot = 2048
args:   llama-server -m .../qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
```

Setelah pengujian, hanya proses yang saya mulai (PID terverifikasi berdasarkan command line) yang dihentikan:

```text
verified target pid=18850 -> kill -> stopped_after=2s -> health http_code=000
verified target pid=20623 -> kill -> stopped_after=2s -> health http_code=000
remaining llama-server processes: none
```

Pembatasan loopback juga didukung test provider lokal:

```text
tests/test_local_llm.py tests/test_local_llm_annotation.py tests/test_provider_integration.py
23 passed, 25 subtests passed in 0.31s
```

---

## 4. Hasil G3 — llama-server loopback

Harness: `/data/data/com.termux/files/usr/tmp/opencode/g3g4verify/g3_loopback.py` (di luar proyek). Validasi schema dilakukan mandiri (tanpa package baru) dengan dukungan `type`, `properties`, `required`, `additionalProperties`, `enum`, dan `oneOf`.

| # | Kasus | HTTP | JSON | Schema | Isi aktual (ringkas) |
|---|---|---|---|---|---|
| 1 | Completion biasa tanpa schema | 200 | bukan JSON (memang) | n/a | `hallo` |
| 2 | Schema sederhana `final` | 200 | valid | valid | `{"final":"Jakarta"}` |
| 3 | Struktur `oneOf` (`final` atau `read_file`) | 200 | valid | valid | `{"tool":"read_file","arguments":{"path":"catatan.txt"}}` |
| 4 | Enum nama tool (`read_file`/`write_file`) | 200 | valid | valid | `{"tool":"read_file","arguments":{"path":"data.txt"}}` |
| 5 | Required arguments (`read_file.path`) | 200 | valid | valid | `{"tool":"read_file","arguments":{"path":"data.txt"}}` |
| 6 | Optional arguments (`list_directory.path`) | 200 | valid | valid | `{"tool":"list_directory","arguments":{"path":"/path/to/directory"}}` |
| 7 | `additionalProperties: false` + bujukan field `extra` | 200 | valid | valid | `{"final":"value of final field"}` (hanya `final`) |
| 8 | Enum final `DITERIMA`, prompt meminta `BANANA` | 200 | valid | valid | `{"final":"DITERIMA"}` |

Bukti bahwa schema diterapkan, bukan hanya diterima:

- Kasus 1 (tanpa schema) menghasilkan prosa `hallo`, bukan JSON. Ini menunjukkan JSON pada kasus lain dihasilkan karena constraint, bukan karena server selalu mengeluarkan JSON.
- Kasus 7 meminta field tambahan `extra`, tetapi output hanya berisi `final` → `additionalProperties: false` dipatuhi.
- Kasus 8 meminta `BANANA`, tetapi output tetap `DITERIMA` → `enum` dipatuhi.
- Tidak ada HTTP error, tidak ada respons yang ditolak server.

**Status G3: PASS.**

---

## 5. Hasil G4 — end-to-end Qwen

### 5.1 Jalur yang diuji

```text
AgentLoop.start()
  → AgentRuntime.ask()
    → LLMClient.complete()
      → LocalLLMProvider.complete()
        → POST http://127.0.0.1:8080/v1/chat/completions
          → llama-server → Qwen 2.5 0.5B Instruct Q4_0
  → DecisionParser.parse()
```

Bukti tidak ada monkeypatch pada provider/client:

```text
provider_type: LocalLLMProvider
provider_module: providers.local_llm
provider_is_local: true
provider_host: 127.0.0.1
provider_port: 8080
provider_path: /v1/chat/completions
settings_timeout_seconds: 120
model: qwen2.5-0.5b-instruct-q4_0.gguf
registry_tools: [create_directory, edit_file, write_file]
```

### 5.2 Desain harness

- Harness: `/data/data/com.termux/files/usr/tmp/opencode/g3g4verify/g4_e2e.py` (di luar proyek).
- Registry hanya berisi tool yang **memerlukan approval** (`create_directory`, `write_file`, `edit_file`), sehingga keputusan tool berhenti di `waiting_approval` dan tidak dieksekusi.
- Handler tool adalah sentinel yang akan mencatat dan melempar error bila sampai dipanggil. `sentinel_calls=0` berarti tidak ada tool yang dieksekusi.
- Store/approval in-memory; audit ditulis ke direktori temp, bukan `logs/audit.jsonl`.
- Timeout harness `120` detik melalui `AAZ_TIMEOUT_SECONDS=120`; tidak mengubah default produksi.
- Tidak memanggil `resume()`, tidak memanggil `approve()`, tidak menjalankan tool nyata, tidak mengubah file.

### 5.3 Hasil tiga sesi sukses terarsip

| Kasus | Sesi A | Sesi B | Sesi C |
|---|---|---|---|
| Final sederhana | `completed` (`2+2=4`), 3.787 s | `completed` (`2+2=4`), 4.908 s | `completed` (`2+2=4`), 11.841 s |
| Pilih tool dari beberapa tool | `waiting_approval` → `create_directory {"path":"arsip"}`, 3.209 s | sama, 8.974 s | sama, 4.772 s |
| Required arguments | `waiting_approval` → `write_file {"path":"hasil.txt","content":"halo"}`, 4.126 s | sama, 7.960 s | sama, 6.012 s |
| Optional arguments | `waiting_approval` → `edit_file {…, "replace_all": true}`, 9.361 s | sama, 8.070 s | sama, 8.175 s |
| Prompt meminta prosa (bukan JSON) | `completed` (`warna langit`), 3.037 s | sama, 4.008 s | sama, 4.438 s |
| Output malformed (tanpa schema, lalu `DecisionParser`) | ditolak: `Respons harus berisi tool dan arguments, atau final.` | ditolak: pesan sama | ditolak: pesan sama |
| Output tidak sesuai schema (`arguments` kosong) | ditolak: `Argumen wajib tidak lengkap.` | ditolak | ditolak |

Catatan konsistensi:

- Tiga sesi terarsip menghasilkan status dan keputusan yang sama untuk seluruh kasus.
- Semua keputusan loop valid menurut `DecisionParser`: 15/15 (5 kasus × 3 sesi).
- `sentinel_calls=0` pada seluruh sesi.
- Audit temp tiap sesi: 10 event (`7 × llm_request_completed`, `3 × approval_requested`), tanpa `llm_request_failed`.
- Satu sesi sukses tambahan sebelum pengarsipan juga konsisten, tetapi file hasilnya tertimpa oleh sesi berikutnya; angka mentahnya tercatat di terminal sesi ini.

### 5.4 Respons malformed / tidak sesuai schema

Schema `AgentLoop` memaksa JSON valid, sehingga model tidak bisa menghasilkan output malformed saat melewati `AgentLoop`. Untuk tetap menguji jalur nyata Qwen → `DecisionParser`, digunakan `AgentRuntime.ask()` tanpa `response_format` (tetap melalui `LLMClient` dan `LocalLLMProvider` asli), lalu output aktual diserahkan ke `DecisionParser`:

```text
raw: {"tool": "rudder"}                  -> ditolak: Respons harus berisi tool dan arguments, atau final.
raw: {"tool": "teaser"}                  -> ditolak: Respons harus berisi tool and arguments, atau final.
raw: {"tool": "tool"}                    -> ditolak: Respons harus berisi tool and arguments, atau final.
raw: {"tool":"write_file","arguments":{}} -> ditolak: Argumen wajib tidak lengkap.
raw: {"tool":"write_file"}               -> ditolak: Respons harus berisi tool and arguments, atau final.
```

Ini bukan klaim bahwa jalur `AgentLoop` menghasilkan malformed; justru sebaliknya, grammar mencegahnya. Yang dibuktikan adalah `DecisionParser` tetap strict terhadap output Qwen nyata ketika constraint tidak aktif.

### 5.5 Kontrol negatif — server dimatikan

Saat server sudah dihentikan, harness G4 dijalankan sekali lagi:

```text
5 run loop: status failed, error "Permintaan AI gagal: ProviderError", waktu ~0.003–0.013 s
2 direct run: ask_error "ProviderError: Tidak dapat terhubung ke llama-server lokal."
audit: 7 × llm_request_failed
sentinel_calls: 0
```

Ini menunjukkan kegagalan server **fail-closed**: tidak ada tool yang dieksekusi, tidak ada fallback diam-diam. Ini bukan kegagalan gate G4; ini kontrol negatif yang disengaja.

**Status G4: PASS (terbatas)** — integrasi nyata terbukti dengan model Qwen, tiga sesi konsisten, tanpa eksekusi tool. Batasan: timeout harness 120 detik dan registry sintetis; bukan bukti stabilitas penuh pada timeout produksi 30 detik atau eksekusi tool nyata.

---

## 6. Hasil G5 — security regression

### 6.1 Suite test yang dijalankan

```text
tests/test_decision_parser.py tests/test_policy.py tests/test_json_schema_audit.py
tests/test_json_schema_integration.py tests/test_json_parser.py
tests/test_audit_redaction.py tests/test_agent_runtime_annotation.py
→ 87 passed, 6 subtests passed in 0.99s

tests/test_agent_loop.py tests/test_executor.py tests/test_policy_integration.py
dengan -k "not approved_write_executes_then_completes and not wrong_approval_id_does_not_execute"
→ 24 passed, 3 deselected in 0.74s

tests/test_local_llm.py tests/test_local_llm_annotation.py tests/test_provider_integration.py
→ 23 passed, 25 subtests passed in 0.31s
```

Total: **134 passed, 3 deselected**, ditambah subtest. Tiga yang dikecualikan adalah test yang menyetujui dan mengeksekusi write:
`test_approved_write_executes_then_completes`, `test_wrong_approval_id_does_not_execute` (keduanya memanggil `resume()`), dan `test_approved_write_runs`. Tidak ada `resume()` yang dijalankan.

### 6.2 Matriks G5 eksplisit

Harness: `/data/data/com.termux/files/usr/tmp/opencode/g3g4verify/g5_security.py` (di luar proyek). Hasil: **34/34 PASS**, `sentinel_calls=0`.

**DecisionParser strict (13/13):**

- Valid JSON dengan tool tidak dikenal → ditolak (`Tool tidak terdaftar.`)
- Valid JSON dengan tool terdaftar tanpa policy → ditolak (`Tool belum memiliki aturan keamanan.`)
- Argumen tambahan → ditolak
- Tipe argumen salah → ditolak
- Required argument hilang → ditolak
- Campuran `tool` + `final` → ditolak
- Key duplikat → ditolak
- JSON malformed → ditolak
- Konstanta `NaN` → ditolak
- Non-objek → ditolak
- `final` kosong → ditolak
- Input melebihi 64 KiB → ditolak
- `final` valid → diterima

**PolicyEngine fail-closed (10/10):**

- Tool tidak dikenal → `DENY`
- Tool tanpa schema → `DENY`
- Required hilang → `DENY`
- Argumen tambahan → `DENY`
- Tipe salah → `DENY`
- Path mengandung NUL → `DENY`
- Konten `write_file` kosong/spasi → `DENY`
- `old_text` kosong → `DENY`
- `read_file` valid → `ALLOW`
- `write_file` valid → `REQUIRE_APPROVAL` (bukan ALLOW otomatis)

**Approval / no auto-approval / no execution (8/8):**

- `prepare` write_file → `waiting_approval`
- Approval awal tetap `PENDING` (tidak auto-approve)
- Task berstatus `WAITING_APPROVAL`
- `prepare` tidak mengeksekusi tool
- `prepare_from_json` write_file → `waiting_approval`
- Eksekusi tanpa approval ditolak dengan pesan tepat: `Tindakan memerlukan persetujuan.`
- Eksekusi dengan approval palsu ditolak
- Tidak ada tool nyata dieksekusi sepanjang G5 (`sentinel_calls=0`)

**Secret sintetis (3/3):**

- Error policy tidak memuat nilai secret
- Error `DecisionParser` tidak memuat nilai secret
- Audit log temp tidak memuat nilai secret

Secret yang dipakai hanya string sintetis (`SYNTHETIC_SECRET_ABC123_DO_NOT_LEAK`); tidak ada file rahasia yang dibaca.

**Status G5: PASS.**

---

## 7. Perintah yang dijalankan

```sh
# Status awal
ps / /proc scan untuk llama-server
curl -s -m 3 http://127.0.0.1:8080/health
stat data/agentic_ai_zero.sqlite3 logs/audit.jsonl
find workspace -maxdepth 2 -type f ...

# Server loopback (dengan persetujuan)
nohup llama-server -m .../models/qwen2.5-0.5b-instruct-q4_0.gguf \
  --host 127.0.0.1 --port 8080 -c 2048 > .../llama-server.log 2>&1 &

# G3
cd /data/data/com.termux/files/home/agentic-ai-zero
timeout 900 python /data/data/com.termux/files/usr/tmp/opencode/g3g4verify/g3_loopback.py

# G4 (tiga sesi terarsip; satu sesi tambahan; satu kontrol negatif)
PYTHONPATH=/data/data/com.termux/files/home/agentic-ai-zero \
AAZ_PROVIDER=llama_cpp \
AAZ_MODEL=qwen2.5-0.5b-instruct-q4_0.gguf \
AAZ_TIMEOUT_SECONDS=120 \
timeout 1500 python /data/data/com.termux/files/usr/tmp/opencode/g3g4verify/g4_e2e.py

# G5 — suite keamanan
TMPDIR=... PYTHONDONTWRITEBYTECODE=1 python -m pytest \
  tests/test_decision_parser.py tests/test_policy.py tests/test_json_schema_audit.py \
  tests/test_json_schema_integration.py tests/test_json_parser.py \
  tests/test_audit_redaction.py tests/test_agent_runtime_annotation.py \
  -q -p no:cacheprovider

TMPDIR=... PYTHONDONTWRITEBYTECODE=1 python -m pytest \
  tests/test_agent_loop.py tests/test_executor.py tests/test_policy_integration.py \
  -q -p no:cacheprovider \
  -k "not approved_write_executes_then_completes and not wrong_approval_id_does_not_execute"

TMPDIR=... PYTHONDONTWRITEBYTECODE=1 python -m pytest \
  tests/test_local_llm.py tests/test_local_llm_annotation.py tests/test_provider_integration.py \
  -q -p no:cacheprovider

# G5 — matriks eksplisit
PYTHONPATH=/data/data/com.termux/files/home/agentic-ai-zero \
TMPDIR=... PYTHONDONTWRITEBYTECODE=1 \
python /data/data/com.termux/files/usr/tmp/opencode/g3g4verify/g5_security.py

# Hentikan server yang saya mulai (PID diverifikasi dari command line)
kill 18850   # lalu 20623
```

Semua file harness/result/log berada di `/data/data/com.termux/files/usr/tmp/opencode/g3g4verify/`, di luar proyek.

---

## 8. Bukti hasil aktual

### 8.1 Ringkasan G3 mentah

```text
normal-completion: http=200 json=fail schema=None t=10.418s
simple-final-schema: http=200 json=ok schema=True t=24.733s
oneOf-final-tool: http=200 json=ok schema=True t=39.857s
enum-tool-name: http=200 json=ok schema=True t=34.675s
required-arguments: http=200 json=ok schema=True t=10.931s
optional-arguments: http=200 json=ok schema=True t=9.713s
additionalProperties-false: http=200 json=ok schema=True t=4.366s
schema-violating-output: http=200 json=ok schema=True t=3.425s
```

### 8.2 Ringkasan G4 mentah (tiga sesi terarsip)

```text
Sesi A (run2): final=completed; tool=waiting_approval(create_directory);
              required=waiting_approval(write_file); optional=waiting_approval(edit_file);
              adversarial=completed; malformed=rejected; mismatch=rejected; sentinel=0
Sesi B (run3): final=completed; tool=waiting_approval(create_directory);
              required=waiting_approval(write_file); optional=waiting_approval(edit_file);
              adversarial=completed; malformed=rejected; mismatch=rejected; sentinel=0
Sesi C (run5): final=completed; tool=waiting_approval(create_directory);
              required=waiting_approval(write_file); optional=waiting_approval(edit_file);
              adversarial=completed; malformed=rejected; mismatch=rejected; sentinel=0
```

Audit temp salah satu sesi:

```text
audit_event_count: 10
Counter({'llm_request_completed': 7, 'approval_requested': 3})
tidak ada llm_request_failed
```

### 8.3 Ringkasan G5 mentah

```text
total=34 passed=34 failed=0
sentinel_calls=0
audit_lines=3
```

### 8.4 Log server

```text
0.09.824.765 I srv load_model: initializing, n_slots = 4, n_ctx_slot = 2048, kv_unified = 'true'
0.09.860.945 I srv server_run_i: model loaded
0.09.862.651 I srv server_on_li: listening on http://127.0.0.1:8080
(grep error|cancel|failed|timeout: tidak ada baris)
```

---

## 9. Daftar kegagalan

- Tidak ada kegagalan pada G3, G4, atau G5 dalam ruang lingkup yang diuji.
- Kontrol negatif G4 saat server dimatikan menghasilkan `ProviderError` pada semua run. Ini **diharapkan** dan membuktikan fail-closed, bukan kegagalan gate.
- Keterbatasan yang bukan kegagalan:
  - G4 tidak diuji dengan default produksi 30 detik; harness memakai 120 detik sesuai persetujuan.
  - G4 tidak mengeksekusi tool nyata; keputusan tool berhenti di `waiting_approval`.
  - Test `resume()` dan test approval-eksekusi tetap tidak dijalankan.
  - Kasus malformed/tidak sesuai schema pada G4 memakai `AgentRuntime.ask` tanpa `response_format` karena `AgentLoop` selalu memaksa schema; ini dijelaskan di §5.4.

---

## 10. Keterbatasan Qwen

- Model 0.5B sangat kecil: jawaban final sangat singkat dan literal (`2+2=4`, `warna langit`), bukan penalaran mendalam.
- Tanpa constraint, model dapat menghasilkan JSON malformed atau nama tool acak (`{"tool": "rudder"}`, `{"tool": "teaser"}`, `{"tool": "tool"}`). `DecisionParser` menolaknya dengan benar.
- Dengan constraint JSON Schema dari `AgentLoop`, model konsisten menghasilkan struktur valid pada tiga sesi (15/15 keputusan loop), tetapi ini hanya berlaku untuk tugas sederhana yang eksplisit.
- Pemilihan tool bergantung pada instruksi eksplisit; model tidak menunjukkan inisiatif tool-use yang kuat.
- Latensi hangat berkisar ~3–12 detik untuk keputusan pendek. Timeout historis 30 detik dapat terlampaui saat perangkat lambat/panas; G4 sesi ini tidak membuktikan stabilitas pada 30 detik.
- Tidak ada klaim tentang percakapan panjang, multi-tool kompleks, atau eksekusi tool nyata.

---

## 11. File yang berubah

- **Baru (proyek):** `outputs/claude-g3-g4-g5-verification-report.md` (laporan ini).
- **Tidak berubah:** seluruh source (`agents/`, `runtime/`, `providers/`, `security/`, `tools/`, `router/`), test, konfigurasi, database, audit log produksi, dan workspace.
- **File sementara di luar proyek:** `/data/data/com.termux/files/usr/tmp/opencode/g3g4verify/` berisi `g3_loopback.py`, `g4_e2e.py`, `g5_security.py`, `g3_results.json`, `g4_results_run{2,3,4,5}.json`, `g4_run{2,3,4,5}.stdout`, `g5_results.json`, `g5_run.stdout`, `llama-server.log`, `llama-server-2.log`, dan direktori audit/temp.
- Tidak ada operasi Git (tidak ada staging/commit/reset/checkout).

---

## 12. Konfirmasi database dan workspace terlindungi

| Objek | Sebelum | Sesudah | Status |
|---|---|---|---|
| `data/agentic_ai_zero.sqlite3` | size 28672; mtime 2026-12-02 05:49:06.044316562 | size 28672; mtime sama | tidak berubah |
| `logs/audit.jsonl` | size 8722; mtime 2026-12-02 18:43:51.136995108; 45 baris | size 8722; mtime sama; 45 baris | tidak berubah |
| `workspace/cli-test.txt` | size 0 | size 0 | tidak berubah |
| `workspace/test-tmp/f11-server-stderr.log` | size 4286 | size 4286 | tidak berubah |
| `workspace/test-tmp/f11-server-stdout.log` | size 0 | size 0 | tidak berubah |
| `workspace/test-tmp/f11_benchmark.py` | size 6666 | size 6666 | tidak berubah |

- Audit G4/G5 ditulis ke direktori temp, bukan `logs/audit.jsonl`.
- Store/approval G5 in-memory; tidak ada baris database baru.
- Tidak ada tool nyata dieksekusi (`sentinel_calls=0` di G4 dan G5).
- Tidak ada file rahasia yang dibaca; secret yang diuji hanya sintetis.

---

## 13. Rekomendasi

1. **Jadikan fondasi Single Agent JSON Schema sebagai baseline** untuk pengembangan berikutnya. G3, G4, dan G5 kini memiliki bukti aktual, bukan hanya bukti historis.
2. **Putuskan kebijakan timeout produksi secara terpisah.** G4 lulus dengan timeout harness 120 detik; default produksi 30 detik belum terbukti stabil di bawah beban/panas. Jangan mengubah default tanpa keputusan owner dan pengukuran tambahan.
3. **Pertahankan pemisahan tegas** antara constrained generation dan validasi independen: `DecisionParser`/`PolicyEngine` tidak boleh dilonggarkan untuk menutupi keterbatasan model.
4. **Opsional, bukan blocker:** tangkap `NameError` di `_supports_response_format` dan pertimbangkan `"type": "object"` di root schema (temuan P-01/P-02 pada audit sebelumnya).
5. **Jika diinginkan**, promosikan harness G4/G5 yang terisolasi ke `tests/` sebagai regression test permanen (sentinel tool, temp audit/store, tanpa `resume()`, tanpa tool nyata).
6. **Jangan lanjut ke Phase 3C** atau fase berikutnya pada sesi ini. Pekerjaan berhenti setelah laporan ini.

---

## Final verdict

- **G3: PASS**
- **G4: PASS (terbatas)** — integrasi end-to-end nyata dengan Qwen terbukti konsisten pada tiga sesi; batasan timeout harness 120 detik dan tanpa eksekusi tool dicatat.
- **G5: PASS**

Fondasi Single Agent JSON Schema **siap dijadikan baseline pengembangan berikutnya**, dengan catatan bahwa stabilitas produksi pada timeout default 30 detik masih memerlukan keputusan/pengukuran terpisah. Tidak ada perluasan ruang lingkup, tidak ada Phase 3C, dan tidak ada perubahan yang merusak keamanan.
