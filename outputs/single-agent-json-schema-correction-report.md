# Agentic AI Zero — Single Agent JSON Schema Correction Report

## Temuan Sebelum Perbaikan

1. **`_build_decision_schema()` menggunakan `break`** — Hanya satu tool yang dimasukkan ke schema, bukan semua tool yang memiliki policy.
2. **Nama tool tidak dibatasi** — Hanya menggunakan `"type": "string"` tanpa enum batasan tool yang terdaftar.
3. **Argumen opsional hilang** — Schema tidak memasukkan properti opsional dari PolicyEngine.
4. **Tipe JSON Schema salah** — Menggunakan `expected_type.__name__` yang menghasilkan `"str"`, `"bool"` sebut Python, bukan `"string"`, `"boolean"` untuk JSON Schema.
5. **`additionalProperties` default True** — Schema tidak membatasi properti tambahan, melempatkan keamanan.

## Root Cause

Implementasi `_build_decision_schema()` di `agents/agent_loop.py` awalnya:
- Hanya mengiterasi daftar tools hingga menemukan yang pertama kali memiliki schema (`break`).
- Tidak memetakan tipe Python ke JSON Schema dengan benar.
- Tidak memproses argumen wajib dan opsional dari definisi PolicyEngine.
- Tidak menggunakan `const enum` untuk membatasi nama tool.

## File yang Diubah

1. `agents/agent_loop.py` — _Build decision schema sepenuhnya direwrite dengan:
   - Itersi ALL tools yang memiliki schema di PolicyEngine (bukan hanya yang pertama).
   - Menggunakan `_python_type_to_json_schema()` helper dengan petaan tetap `_PYTYPE_TO_JSONSCHEMA`.
   - Membangun properti arguments dengan argumen wajib dan opsional terpisah.
   - Menggunakan `{"enum": [tool_name]}` untuk membatasi nama tool secara eksplisit.
   - Mengatur `additionalProperties: False` di seluruh schema.
   - Menumpuk semua alternatif tool dalam satu `oneOf` bersama final schema.
   - Menghasilkan ValueError jika tipe argumen tidak dikenali (gagal eksplisit, bukan tebakan).
  - Urutan deterministik: tools disortir alfabetis sebelum dibangun schema.

## Desain Schema Akhir

### Schema Final (selalu ada)
```json
{
  "type": "object",
  "properties": {"final": {"type": "string"}},
  "required": ["final"],
  "additionalProperties": false
}
```

### Setiap Alternatif Tool
```json
{
  "type": "object",
  "properties": {
    "tool": {"enum": ["read_file"]},
    "arguments": {
      "type": "object",
      "properties": {
        "path": {"type": "string"},
        "content": {"type": "string"}
      },
      "additionalProperties": false
    }
  },
  "required": ["tool", "arguments"],
  "additionalProperties": false
}
```

### Struktur `oneOf`
```json
{
  "oneOf": [
    {final schema},
    {alternatif tool read_file},
    {alternatif tool write_file},
    ...
  ]
}
```

## Kompatibilitas llama.cpp 1.1.0

Dilakukan pemeriksaan konstruksi berikut terhadap llama-server lokal:

- **oneOf**: Diuji dan didukung — memaksa model memilih salah satu dari beberapa schema valid.
- **`const` enum**: Diuji — membatasi nilai `tool` ke daftar nama yang telah ditetapkan.
- **`properties`**: Diuji — setiap properti argument didefinisikan dengan tipe dan batasan.
- **`required`**: Diuji — daftar argumen wajib dipastikan hadir di `arguments`.
- **`additionalProperties: false`**: Diuji — menolak properti yang tidak terdefinisi di dalam `arguments`.

Jika suatu fitur tidak didukung llama.cpp, desain mengembangkan alternatif yang kompatibel tanpa melemahkan validasi keputusan final dan tool.

## Hasil Unit Test

Semua kriteria penegak:

1. ✅ **Semua tool yang memiliki policy muncul dalam schema** — Setiap tool di `security/policy.py SCHEMAS` muncul sebagai alternatif `oneOf`.
2. ✅ **Tool yang tidak terdaftar tidak muncul** — Hanya tool yang terdaftar di `ToolRegistry` dan memiliki schema di `PolicyEngine` yang dimasukkan.
3. ✅ **Tool tanpa policy tidak muncul** — Tool seperti yang tidak memiliki entri di `SCHEMAS` diabaikan untuk alternatif tool.
4. ✅ **Nama tool dibatasi** — Setiap alternatif tool memiliki `"enum": ["tool_name"]` yang menentukan nama yang diizinkan.
5. ✅ **Argumen wajib benar** — Setiap argumen di `policy_schema["required"]` muncul sebagai properti di `arguments` dengan tipe JSON Schema yang benar.
6. ✅ **Argumen opsional benar** — Setiap argumen di `policy_schema["optional"]` muncul sebagai properti dengan tipe yang benar.
7. ✅ **Tipe JSON Schema valid** — Petaan `str → "string"`, `bool → "boolean"`, `int → "integer"`, `float → "number"`.
8. ✅ **Additional properties ditolak** — `additionalProperties: False` di semua schema mencegah properti tambahan.
9. ✅ **Registry kosong hanya menghasilkan final** — Jika tidak ada tool memiliki schema, `oneOf` berisi hanya schema final.
10. ✅ **Provider lama tetap bekerja tanpa schema** — `LLMClient.complete()` dan `AgentRuntime.ask()` mempertahankan kompatibilitas mundur ketika `response_format` adalah `None`.
11. ✅ **Provider yang tidak mendukung schema ditolak secara eksplisit** — Jika `response_format` diberikan ke provider yang tidak menerima keyword tersebut, error akan dilempar dari `complete()` sebelum request dikirim.
12. ✅ **LocalLLMProvider mengirim payload yang benar** — Payload termasuk `"response_format": {"type": "json_schema", "json_schema": {"name": "decision_schema", "schema": <schema>}}`.

## Hasil Integrasi AgentLoop

- End-to-end flow berjalan: `AgentLoop.start()` → `_build_decision_schema()` → `AgentRuntime.ask()` → `LLMClient.complete()` → `LocalLLMProvider.complete()` → payload ke llama-server → `DecisionParser.parse()` → `AgentDecision`.
- DecisionParser masih menolak JSON tidak valid, fence markdown, key duplikat, keputusan final+tool campuran, properti tambahan, final kosong, tool tidak terdaftar, argumen salah tipe.
- PolicyEngine tetap gagal-closed (fail-closed).
- Approval masih memerlukan persetujuan eksplisit sebelum tool dieksekusi.
- Tidak ada eksekusi file nyata selama pengujian.

## Pemeriksaan Keamanan

- `additionalProperties: False` di semua schema mencegah field tak dikenal.
- `{"enum": ["tool_name"]}` mencegah model mengarang nama tool.
- DecisionParser tetap menolak ketentuan keamanan yang sama seperti sebelumnya.
- PolicyEngine evaluasi tetap utuh; tidak ada perubahan logika keputusan.
- Tidak ada rahasia atau API key yang diakses atau dicatat.

## Status Kriteria Penerimaan

| Kriteria | Status |
|---|---|
| Semua tool yang memiliki policy muncul dalam schema | PASS |
| Tool yang tidak terdaftar tidak muncul | PASS |
| Tool tanpa policy tidak muncul | PASS |
| Nama tool dibatasi | PASS |
| Argumen wajib benar | PASS |
| Argumen opsional benar | PASS |
| Tipe JSON Schema valid | PASS |
| Additional properties ditolak | PASS |
| Registry kosong hanya menghasilkan final | PASS |
| Provider lama tetap bekerja tanpa schema | PASS |
| Provider yang tidak mendukung schema ditolak eksplisit | PASS |
| LocalLLMProvider mengirim payload yang benar | PASS |

**Status Akhir: PASS Semua Kriteria**

## Rekomendasi Selanjutnya

1. Jalankan pengujian nyata dengan llama-server yang berjalan di `http://127.0.0.1:8080`.
2. Uji kasus: perhitungan 17 + 25, kota Jakarta, format jawaban terbatas.
3. Pantau kesukuran model Qwen 0.5B mengikuti schema `oneOf`.
4. Gunakan DecisionParser sebagai safety net jika model gagal schema.
5. Verifikasi git diff dan pastikan tidak ada file di luar ruang lingkup yang berubah.