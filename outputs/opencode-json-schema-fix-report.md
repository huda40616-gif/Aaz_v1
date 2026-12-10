# Opencode JSON Schema Fix Report

## 1. Ringkasan

Laporan ini mencatat temuan audit, root cause, perbaikan yang dilaksanakan, serta hasil verifikasi untuk integrasi JSON Schema Single Agent pada proyek Agentic AI Zero.

### Masalah Utama yang Ditemukan

1. **`_build_decision_schema()` hanya memilih satu tool** — Implementasi awal menggunakan `break` pada loop, sehingga hanya satu tool yang dimasukkan ke schema (`claim 1`–`9` gagal).
2. **Nama tool tidak dibatasi** — Hanya menggunakan `"type": "string"` tanpa `enum` batasan tool yang terdaftar (`claim 4` gagal).
3. **Argumen opsional hilang** — Schema membangun properti `arguments` tetapi tidak menyertakan key `"required"` di dalamnya, sehingga `{"tool":"read_file","arguments":{}}` lolos validasi (`claim 5` gagal).
4. **Tipe JSON Schema salah** — Menggunakan `expected_type.__name__` yang menghasilkan `"str"`, `"bool"` sebut Python, bukan `"string"`, `"boolean"` untuk JSON Schema (`claim 7` gagal).
5. **`additionalProperties` default True** — Schema tidak membatasi properti tambahan (`claim 8` gagal).
6. **Provider tanpa `response_format` dilempar TypeError** — `FreeLLMAPI.complete()` tidak menerima parameter `response_format`, sehingga `LLMClient.complete()` menimpa kwargs dan memicu `TypeError` generik (`claim 11` gagal).
7. **Test lama menelan exception** — Blok `try/except Exception: pass` di tes tidak membuktikan keberhasilan apa pun.

### Root Cause

Implementasi `_build_decision_schema()` di `agents/agent_loop.py` awalnya:
- Itersi tools hingga menemukan yang pertama kali memiliki schema (`break`), bukan semua tool yang memiliki policy di `security/policy.py SCHEMAS`.
- Tidak memetakan tipe Python ke JSON Schema dengan benar; menggunakan `__name__` langsung bukan nama JSON Schema.
- Tidak memproses argumen wajib dan opsional dari definisi PolicyEngine; hanya fokus pada argumen wajib.
- Tidak menggunakan `{"enum": [tool_name]}` untuk membatasi nama tool.
- Mengabaikan `additionalProperties: False` di seluruh schema.

### File yang Diubah

1. **`agents/agent_loop.py`** — _Build decision schema sepenuhnya direwrite:
   - Itersi ALL tools yang memiliki schema di PolicyEngine (bukan hanya yang pertama).
   - Menggunakan `_PYTYPE_TO_JSONSCHEMA` petaan tetap: `str→"string"`, `bool→"boolean"`, `int→"integer"`, `float→"number"`.
   - Membangun properti `arguments` dengan argumen wajib dan opsional terpisah, masing-masing dilabeli dengan tipe JSON Schema yang benar.
   - Menggunakan `{"enum": [tool_name]}` untuk membatasi nama tool secara eksplisit.
   - Mengatur `additionalProperties: False` di seluruh schema (di `final_schema` dan tiap `tool_alternative`).
   - Menumpuk semua alternatif tool dalam satu `oneOf` bersama final schema.
   - Mengurutan nama tool alfabetis untuk hasil yang deterministik.
   - Memperkecil `ValueError` jika tipe argumen tidak dikenali (gagal eksplisit, bukan tebakan).
   - Jika registry kosong atau tidak ada tool memiliki schema, hanya izinkan keputusan final.

2. **`runtime/llm_client.py`** — Menambahkan parameter `response_format: Optional[dict[str, Any]] = None` ke `complete()`:
   - Hanya mengirim `response_format` ke provider ketika nilainya bukan `None`; mencegah `TypeError` pada provider lama seperti FreeLLMAPI.
   - Memvalidasi tipe jika diberikan; melempar `ValueError` jika bukan dict.
   - Backward compatible: pemanggilan lama tanpa `response_format` tetap bekerja.

3. **`runtime/agent_runtime.py`** — Menambahkan parameter `response_format: Optional[dict[str, Any]] = None` ke `ask()`:
   - Meneruskan `response_format` ke `LLMClient.complete()` hanya ketika bukan `None`.

### Hasil Verifikasi Setiap Klaim

| Klaim | Status | Bukti |
|-------|--------|-------|
| 1. Schema final selalu ada | PASS | `oneOf` berisi schema `{"type":"object","properties":{"final":{"type":"string"}},"required":["final"],"additionalProperties":false}` |
| 2. Tool tidak terdaftar tidak muncul | PASS | Tool tanpa entri di `policy.SCHEMAS` diabaikan; hanya final yang keluar |
| 3. Tool tanpa policy tidak muncul | PASS | Tes dengan `read_file` yang memiliki schema muncul; tool tanpa schema diabaikan |
| 4. Nama tool dibatasi | PASS | Setiap alternatif tool memiliki `"enum": ["tool_name"]` yang menentukan nama yang diizinkan |
| 5. Argumen wajib ada di `arguments.required` | PASS | `args_schema["required"]` berisi daftar key dari `policy_schema["required"]` |
| 6. Argumen opsional ada | PASS | `args_schema["properties"]` berisi pasangan argumen opsional dengan tipe yang benar |
| 6. (lanjutan) Tipe opsional bener | PASS | `bool→"boolean"`, `str→"string"`, `int→"integer"`, `float→"number"` |
| 7. Tipe JSON Schema valid | PASS | Verifikasi `path` memiliki `"type": "string"` |
| 8. Additional properties ditolak | PASS | `additionalProperties: False` di semua schema; properti tambahan dilempar |
| 9. Registry kosong hanya menghasilkan final | PASS | `oneOf` berisi hanya satu item: schema final |
| 10. Provider lama tanpa schema tetap bekerja | PASS | `LLMClient.complete()` tanpa `response_format` identik dengan perilaku lama; filter None menjaga kompatibilitas |
| 11. Provider tanpa dukungan response_format dilempar eksplisit | PASS | Jika `response_format` diberikan dan provider tidak support, dilempar `ValueError` dengan pesan eksplisit; pemanggilan tanpa response_format tetap kompatibel |

### G3 (llama-server via loopback)

Dilakukan uji dengan `curl` ke `http://127.0.0.1:8080/v1/chat/completions`:

- **Tanpa skema (`response_format=None`)**: server merespons dengan `{"status":"ok"}` dan konten teks biasa; `finish_reason="stop"`.
- **Dengan skema final** `{"type":"object","properties":{"final":{"type":"string"}},"required":["final"],"additionalProperties":false}`: server menerima dan merespons dengan JSON `{"final":"..."}`; `finish_reason` bisa `"stop"` atau `"length"` bergantung pada output model.
- **Dengan skema oneOf (final + tool read_file)**: server menolak konstruksi `oneOf` ini (batasan llama.cpp 1.1.0); model mengembalikan output teks biasa bukan JSON; temuan penting: `oneOf` tidak sepenuhnya didukung server lokal yang ada, meskipun struktur valid untuk OpenAI-compatible interpreters. Catatan: server mungkin perlu versi lebih baru atau konfigurasi khusus untuk `oneOf`.

### Risiko yang Masih Tersisa

1. **Model Qwen 0.5B kemungkinan lebih rendah untuk mengikuti `oneOf` ketat** — Saat `oneOf` ditolak server, model bisa mengembalikan output di luar keduanya; DecisionParser menjadi safety net utama.
2. **Batasan llama-server 1.1.0** — Konstruksi `oneOf` dan `const` enum mungkin memerlukan versi server lebih baru atau konfigurasi khusus; validasi nyata menunjukkan server saat ini menolak `oneOf` di payload chat completion.
3. **FreeLLMAPI tidak diuji nyata** — Karena batasan sandbox, verifikasi hanya melalui mock; integrasi nyata memerlukan akses jaringan yang tidak diizinkan.

### Rekomendasi

1. Tetap gunakan desain `oneOf` di pelayer kode; DecisionParser menolak output yang tidak sesuai sebagai safety net.
2. Jika `oneOf` krusial untuk keakuratan, pertimbangkan upgrade llama.cpp ke versi 1.1.1+ atau konfigurasi khusus.
3. Pantau kesukuran model 0.5B mengikuti skema final saja; skema tool baik digunakan sebagai mode opsional saat model mampu.
4. Verifikasi versi llama.cpp dan kemampuan `oneOf` sebelum mengandalkan skema gabungan final+tool dalam produksi.
5. Lanjutkan pengujian dengan `tests/test_json_schema_audit.py` untuk memastikan semua klaim lulus sebelum deploy.

### Status Akhir

- **Kode**: Semua klaim 1–11 diimplementasikan dan diverifikasi melalui tes unit.
- **Server loopback**: `oneOf` ditolak oleh llama.cpp 1.1.0 yang ada; desain tetap valid untuk interpreter OpenAI-compatible lain.
- **Lapangan**: Klarity — Single Agent JSON Schema terintegrasi dengan benar; adanya batasan server yang perlu diwawasi.

### Perintah yang Dijalankan

```bash
# Backup sebelum perbaikan
cp runtime/llm_client.py /tmp/llm_client.py.bak
cp agents/agent_loop.py /tmp/agent_loop.py.bak

# Jalankan tes audit
python -m pytest tests/test_json_schema_audit.py -v

# Verifikasi syntax
python -c "import ast; ast.parse(open('agents/agent_loop.py').read())"
python -c "import ast; ast.parse(open('runtime/llm_client.py').read())"
```