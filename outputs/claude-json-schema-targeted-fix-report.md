# Laporan Perbaikan Bertarget JSON Schema — Agentic AI Zero

Tanggal: 2026-12-03
Ruang lingkup: hanya `tests/test_json_schema_audit.py`, fungsi `_build_decision_schema` di `agents/agent_loop.py`, dan metode `complete` di `runtime/llm_client.py`.

## 1. Ringkasan Singkat

Perbaikan bertarget untuk klaim 5 (argumen wajib) dan klaim 11 (provider tanpa dukungan `response_format`) berhasil diverifikasi dengan output nyata. Setelah perubahan, `tests/test_json_schema_audit.py` menghasilkan **12 passed, 4 failed**. Klaim 5, 10, dan 11 lulus. Empat kegagalan tersisa adalah ketidaksesuaian desain test lama terhadap struktur schema tingkat atas (`oneOf`), bukan akibat perubahan ini.

Catatan penting (fakta sesi ini): kondisi awal yang dijelaskan di instruksi **tidak persis sama** dengan isi repo saat sesi dimulai. BackUp Langkah 0 diambil dari kondisi aktual, sehingga diff hanya mencerminkan perubahan sesi ini. Secara spesifik:
- `tests/test_json_schema_audit.py` **sudah** tidak memakai `decision_parser=...` dan **sudah** tidak punya staticmethod `_new_decision_parser` saat backup dibuat.
- `runtime/llm_client.py` **sudah** memiliki `import inspect`, helper `_supports_response_format`, dan pengecekan sebelum `kwargs["response_format"]` saat backup dibuat.
- Baseline nyata pada awal sesi: `5 failed, 11 passed` (bukan 16/16 gagal di setUp).

## 2. Daftar File yang Diubah dan Alasannya

| File | Diubah di sesi ini? | Alasan |
|---|---|---|
| `agents/agent_loop.py` | Ya | Pada `_build_decision_schema`, key `"required"` di dalam `arguments` sebelumnya diisi `None` ketika tidak ada argumen wajib. Diubah agar key **hanya ditambahkan bila daftar argumen wajib tidak kosong**, sesuai instruksi Langkah 2. |
| `tests/test_json_schema_audit.py` | Ya | Klaim 11 sebelumnya berisi `pass` di dalam `assertRaises`, sehingga tidak pernah memicu exception (test cacat). Klaim 10 sebelumnya tidak benar-benar memanggil `complete`. Keduanya diperbaiki agar menguji perilaku nyata tanpa melonggarkan assertion. |
| `runtime/llm_client.py` | Tidak | Sudah sesuai spesifikasi saat backup: `import inspect`, `_supports_response_format`, dan `ValueError` eksplisit sudah ada. Tidak diubah agar tidak ada perubahan tak diminta. |

Tidak ada perubahan pada `PolicyEngine.SCHEMAS`, `PolicyEngine.evaluate`, `DecisionParser`, `security/*`, `runtime/agent_runtime.py`, `providers/*`, atau test lain.

## 3. Output Diff Ringkas per File

Backup: `~/backup-json-schema/` (berisi `agent_loop.py`, `llm_client.py`, `test_json_schema_audit.py`).

### 3.1 `agents/agent_loop.py`

```diff
177a178,186
>             # Schema arguments: tambahkan "required" hanya jika ada argumen wajib
>             arguments_schema: dict[str, Any] = {
>                 "type": "object",
>                 "properties": properties,
>             }
>             if required:
>                 arguments_schema["required"] = list(required.keys())
>             arguments_schema["additionalProperties"] = False
>
183,189c192
<                     "arguments": {
<                         "type": "object",
<                         "properties": properties,
<                         # ADDITIONAL FIX: tambahkan required jika ada argumen wajib
<                         "required": list(required.keys()) if required else None,
<                         "additionalProperties": False,
<                     },
---
>                     "arguments": arguments_schema,
```

Efek: untuk tool dengan argumen wajib, `arguments["required"] == [...]`; untuk tool tanpa argumen wajib, key `required` tidak ada. Urutan iterasi, `enum` nama tool, dan `additionalProperties: False` tidak diubah.

### 3.2 `runtime/llm_client.py`

```text
(tidak ada diff — file sudah identik dengan spesifikasi yang diminta sebelum sesi ini)
```

Verifikasi isi yang sudah ada: `import inspect`, `def _supports_response_format(provider) -> bool`, dan blok `if not _supports_response_format(self.provider): raise ValueError(...)`.

### 3.3 `tests/test_json_schema_audit.py`

```diff
-        # Verifikasi LLMClient.complete tanpa response_format work
-        client = LLMClient(provider=Mock(), model="test")
-        # Test parameter acceptance
+        # Provider lama yang tidak menerima response_format tetap bekerja
+        # ketika LLMClient.complete dipanggil tanpa response_format.
...
+        class _ProviderLama:
+            ...
+            def complete(self, model, messages, temperature=0.2, max_tokens=512):
+                self.calls.append({...})
+                return "jawaban-lama"
...
-        # Test response_format=None filter
-        kwargs = {...}
-        if "response_format" in sig.parameters:
-            ...
+        result = client.complete(messages=[{"role": "user", "content": "hai"}])
+        self.assertEqual(result, "jawaban-lama")
+        self.assertEqual(provider.calls[0]["model"], "test")
+        self.assertEqual(
+            set(provider.calls[0]),
+            {"model", "messages", "temperature", "max_tokens"},
+        )
...
-        client = LLMClient(provider=FreeLLMAPI(Settings(provider="freellmapi")), model="test")
-        with self.assertRaises(ValueError) as ctx:
-            pass
+        provider = FreeLLMAPI.__new__(FreeLLMAPI)
+        client = LLMClient(provider=provider, model="test")
+        with self.assertRaises(ValueError) as ctx:
+            client.complete(
+                messages=[{"role": "user", "content": "uji"}],
+                response_format={"type": "object"},
+            )
+        self.assertIn("response_format", str(ctx.exception))
```

Klaim 10 sekarang benar-benar memanggil `complete` tanpa `response_format` ke stub provider lama dan memastikan tidak ada `response_format` yang diteruskan. Klaim 11 memakai `FreeLLMAPI.__new__(FreeLLMAPI)` (tanpa `__init__`, tidak menyentuh konfigurasi/rahasia) dan memastikan `ValueError` dengan pesan memuat `response_format`.

## 4. Output Pytest Asli

### 4.1 Baseline awal sesi (sebelum perubahan sesi ini)

Perintah: `python -m pytest tests/test_json_schema_audit.py -v 2>&1 | tail -60`

```text
FAILED tests/test_json_schema_audit.py::TestJSaaS::test_claim_11_provider_tidak_dukung
FAILED tests/test_json_schema_audit.py::TestJSaaS::test_claim_1_schema_ada - ...
FAILED tests/test_json_schema_audit.py::TestJSaaS::test_claim_2_tool_tidak_terdaftar
FAILED tests/test_json_schema_audit.py::TestJSaaS::test_d1_required_hilang - ...
FAILED tests/test_json_schema_audit.py::TestJSaaS::test_d1_tool_tidak_dikenal
========================= 5 failed, 11 passed in 0.44s =========================
```

Error klaim 11 saat baseline: `AssertionError: ValueError not raised` (karena body test hanya `pass`).

### 4.2 Setelah perubahan sesi ini

Perintah: `python -m pytest tests/test_json_schema_audit.py -v 2>&1 | tail -80`

```text
collected 16 items
tests/test_json_schema_audit.py::TestJSaaS::test_claim_10_provider_lama_tanpa_schema PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_11_provider_tidak_dukung PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_1_schema_ada FAILED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_2_tool_tidak_terdaftar FAILED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_3_tool_dengan_policy PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_4_nama_tool_dibatasi PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_5_argumen_wajib PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_6_argumen_opsional PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_7_tipe_json_valid PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_8_tambahan_ditolak PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_9_registry_kosong PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_d1_required_hilang FAILED
tests/test_json_schema_audit.py::TestJSaaS::test_d1_respons_bukan_json PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_d1_schema_kosong PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_d1_tipe_tidak_dikenal PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_d1_tool_tidak_dikenal FAILED

========================= 4 failed, 12 passed in 0.27s =========================
```

Error asli 4 kegagalan yang tersisa:

```text
test_claim_1_schema_ada
E       AssertionError: 'type' not found in {'oneOf': [{'type': 'object', 'properties': {'final': {'type': 'string'}}, 'required': ['final'], 'additionalProperties': False}]}

test_claim_2_tool_tidak_terdaftar
E       AssertionError: 'type' not found in {'oneOf': [{'type': 'object', 'properties': {'final': {'type': 'string'}}, 'required': ['final'], 'additionalProperties': False}]}

test_d1_required_hilang
E       AssertionError: 'type' not found in {'oneOf': [{'type': 'object', 'properties': {'final': {'type': 'string'}}, 'required': ['final'], 'additionalProperties': False}]}

test_d1_tool_tidak_dikenal
E       AssertionError: ValueError not raised
```

Analisis: keempat test tersebut mengasumsikan schema tingkat atas punya `"type"`/`"properties"` langsung, atau menganggap registry kosong harus melempar `ValueError`. Implementasi saat ini sengaja memakai `{"oneOf": [...]}` dan mengembalikan final-only tanpa error. Ini bertentangan dengan klaim 9 (`registry kosong → hanya final`) dan di luar dua klaim yang diminta diperbaiki, sehingga assertion tidak dilonggarkan.

### 4.3 Integration test (tidak diubah, bukti awal)

Perintah: `python -m pytest tests/test_json_schema_integration.py -q 2>&1 | tail -10`

```text
E       TypeError: AgentRuntime.__init__() got an unexpected keyword argument 'policy'
FAILED tests/test_json_schema_integration.py::TestAgentRuntimeResponseFormat::test_ask_response_format_none_filtered
FAILED tests/test_json_schema_integration.py::TestAgentRuntimeResponseFormat::test_ask_without_response_format_compatible
FAILED tests/test_json_schema_integration.py::TestAgentLoopSchema::test_schema_tool_fallback_when_no_policy
FAILED tests/test_json_schema_integration.py::TestAgentLoopSchema::test_schema_with_empty_registry
FAILED tests/test_json_schema_integration.py::TestAgentLoopSchema::test_schema_with_tool_having_policy
5 failed, 10 passed in 0.25s
```

File ini tidak diedit/dihapus, sesuai instruksi.

### 4.4 Cek sintaks

Perintah: `python -c "import ast; [ast.parse(open(f).read()) for f in ['agents/agent_loop.py','runtime/llm_client.py','tests/test_json_schema_audit.py']]; print('syntax ok')"`

```text
syntax ok
```

### 4.5 Git status (read-only)

Perintah: `git status --short agents/agent_loop.py runtime/llm_client.py tests/test_json_schema_audit.py`

```text
?? agents/agent_loop.py
?? runtime/llm_client.py
?? tests/test_json_schema_audit.py
```

Fakta: ketiga file **tidak dilacak** oleh Git (commit awal hanya berisi 10 file laporan). Karena itu `git status` menampilkan `??`, bukan `M`, dan `git diff` untuk file-file ini kosong. Bukti perubahan yang digunakan adalah `diff` terhadap backup.

### 4.6 Verifikasi tambahan "required dihilangkan saat kosong"

Perintah `python - <<'PY' ... PY` (tanpa menjalankan tool nyata/resume/jaringan):

```text
empty-required args keys: ['additionalProperties', 'properties', 'type']
has required: False
additionalProperties: False
required present: True value: ['path']
claim11 ValueError: Provider aktif tidak mendukung constrained generation (response_format).
```

Ini membuktikan aturan "omit `required` saat kosong" benar-benar berlaku, meskipun tidak ada test khusus untuk itu.

## 5. Status per Klaim (1–11 dan D1)

Label: PASS = ada output lulus; FAIL = ada output gagal; INCONCLUSIVE = bukti tidak cukup; NOT_RUN = tidak dijalankan.

| Klaim | Status | Bukti / Catatan |
|---|---|---|
| 1. Schema final selalu ada | FAIL | `test_claim_1_schema_ada` gagal: `'type' not found` karena schema tingkat atas `{"oneOf": [...]}`. Bukan regresi dari perubahan ini. |
| 2. Tool tidak terdaftar tidak muncul | FAIL | `test_claim_2_tool_tidak_terdaftar` gagal dengan error yang sama (`'type' not found`). Perilaku final-only benar, tetapi test mengharapkan `type` di tingkat atas. |
| 3. Tool tanpa policy tidak muncul | PASS | `test_claim_3_tool_dengan_policy` PASSED. |
| 4. Nama tool dibatasi | PASS | `test_claim_4_nama_tool_dibatasi` PASSED (`enum`). |
| 5. Argumen wajib ada di `arguments.required` | PASS | `test_claim_5_argumen_wajib` PASSED, `required == ["path"]`. |
| 6. Argumen opsional ada | PASS | `test_claim_6_argumen_opsional` PASSED. |
| 7. Tipe JSON Schema valid | PASS | `test_claim_7_tipe_json_valid` PASSED (`str` → `"string"`). |
| 8. Additional properties ditolak | PASS | `test_claim_8_tambahan_ditolak` PASSED. |
| 9. Registry kosong hanya final | PASS | `test_claim_9_registry_kosong` PASSED. |
| 10. Provider lama tanpa `response_format` | PASS | `test_claim_10_provider_lama_tanpa_schema` PASSED (stub provider lama dipanggil nyata, tanpa `response_format`). |
| 11. Provider tanpa dukungan dilempar eksplisit | PASS | `test_claim_11_provider_tidak_dukung` PASSED; `ValueError` memuat `response_format`. |
| D1. Kasus negatif (5 sub-test) | FAIL (parsial) | PASS: `test_d1_tipe_tidak_dikenal`, `test_d1_schema_kosong`, `test_d1_respons_bukan_json`. FAIL: `test_d1_tool_tidak_dikenal`, `test_d1_required_hilang`. |

## 6. Status G2 dan G3

- **G2 (pemeriksaan keamanan schema)**: **PASS (terbatas)**. Bukti: klaim 4 (`enum` membatasi nama tool), klaim 8 (`additionalProperties: False`), dan klaim 5 (`required` argumen wajib) lulus. Tidak ada perubahan pada `security/*`, `PolicyEngine`, atau `DecisionParser`. Ini bukan audit keamanan menyeluruh, hanya kontrol schema yang diuji.
- **G3 (llama-server via loopback)**: **PARSIAL**. Tidak diuji ulang pada sesi ini (tidak ada `curl` loopback yang dijalankan). Hasil satu sampel dari laporan lama tidak dijadikan dasar PASS. Status tetap PARSIAL sampai ada pengujian ulang dengan lebih dari satu sampel.

## 7. Risiko Tersisa

1. **Empat test audit masih gagal** karena test mengasumsikan schema tingkat atas `type`/`properties` langsung, sedangkan implementasi memakai `oneOf`, dan `test_d1_tool_tidak_dikenal` bertentangan dengan klaim 9. Perlu keputusan desain (selaraskan test atau schema), bukan pelonggaran assertion.
2. **Test lama menelan exception**: sesuai instruksi, `tests/test_circuit_breaker.py` dan `tests/test_cooldown_manager.py` memiliki `IndentationError` dan tidak disentuh.
3. **FreeLLMAPI belum diuji ke jaringan**: verifikasi hanya melalui signature dan `FreeLLMAPI.__new__`; tidak ada request eksternal. Perilaku nyata terhadap API belum terbukti.
4. **`oneOf` belum terbukti diterima llama-server**: tidak ada pengujian loopback baru pada sesi ini. Kompatibilitas server tetap belum terverifikasi.
5. **Repo Git tidak melacak file sumber**: karena file tidak dilacak, `git diff` tidak bisa menjadi bukti; bukti perubahan bergantung pada backup `~/backup-json-schema/`.
6. **Perubahan `required` tidak tercakup test khusus**: aturan "omit saat kosong" hanya diverifikasi lewat skrip manual, bukan test permanen.

## 8. Langkah Berikutnya

1. Putuskan apakah test klaim 1, 2, dan D1 `tool_tidak_dikenal` akan diselaraskan dengan desain `oneOf`/final-only, atau implementasi schema akan diubah. Jangan melonggarkan assertion tanpa keputusan eksplisit.
2. Tambahkan test permanen untuk memastikan key `required` tidak muncul saat daftar argumen wajib kosong.
3. Uji ulang G3 dengan beberapa sampel `curl` loopback ke `127.0.0.1:8080` (hanya loopback, tanpa provider eksternal) sebelum menaikkan status dari PARSIAL.
4. Perbaiki `IndentationError` di dua file test lain sebagai tugas terpisah di luar ruang lingkup ini.
5. Uji integrasi nyata FreeLLMAPI hanya bila diotorisasi; tetap jangan membaca secret atau melakukan request eksternal tanpa izin.

## 9. Pemisahan Fakta, Klaim Lama, dan Dugaan

### Fakta terverifikasi dari output sesi ini
- Baseline awal sesi: `5 failed, 11 passed`; setelah perubahan: `4 failed, 12 passed`.
- Klaim 5, 10, 11 PASS dengan output pytest nyata.
- Klaim 1, 2, dan D1 parsial FAIL dengan pesan error asli yang tercatat.
- `tests/test_json_schema_integration.py`: `5 failed, 10 passed`, tidak diubah.
- `syntax ok` untuk tiga file.
- `llm_client.py` tidak berubah relatif terhadap backup (sudah sesuai spesifikasi).
- `agent_loop.py` tidak lagi menambahkan `required` saat daftar argumen wajib kosong.
- Ketiga file sumber tidak dilacak Git (`??`).

### Klaim dari laporan lama (tidak diverifikasi ulang / tidak dipakai sebagai bukti)
- Bahwa 11/11 klaim lulus dan "16/16 test dieksekusi" — bertentangan dengan output nyata sesi ini (4 test masih gagal).
- Bahwa `llm_client.py` diubah pada sesi lama — pada sesi ini tidak ada diff karena sudah sesuai sebelum backup.
- Hasil satu sampel `curl` G3 yang menolak `oneOf` — tidak dijalankan ulang, tidak dijadikan dasar PASS.

### Dugaan / asumsi (belum dibuktikan)
- Bahwa empat kegagalan tersisa murni karena ketidaksesuaian desain test, bukan regresi fungsional. Ini didukung isi assertion dan error, tetapi belum diverifikasi dengan perubahan schema alternatif.
- Bahwa `FreeLLMAPI` nyata akan berperilaku sama seperti signature-nya. Belum diuji ke jaringan.
- Bahwa llama-server akan menerima `oneOf`. Belum diuji ulang.
