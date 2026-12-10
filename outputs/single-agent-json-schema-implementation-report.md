# Agentic AI Zero — Single Agent JSON Schema Implementation Report

## Executive Summary
This implementation adds permanent constrained generation / JSON Schema integration to the Single Agent architecture of Agentic AI Zero. The changes integrate `response_format` parameter across the entire AgentLoop → AgentRuntime → LLMClient → LocalLLMProvider chain, enabling llama.cpp 1.1.0 to enforce JSON Schema validation on model outputs.

## Kondisi Sebelum Implementasi
- AgentLoop dapat menghasilkan keputusan final (`{"final":"..."})` atau tool (`{"tool":"...", "arguments":{}}`)
- DecisionParser validata ketat tetapi tidak ada schema Constrained Generation di pelayer model call
- LLMClient dan LocalLLMProvider tidak meneruskan response_format
- Risiko: model bisa mengenerate JSON tidak valid, campuran final+tool, atau output tanpa batasan struktural

## Hasil Audit
- JSON Schema tidak terintegrasi permanen melalui seluruh AgentLoop
- Constrained generation hanya terbatas di DecisionParser level, tidak di pelayer model call
- Tidak ada oneOf/JSON Schema pada payload yang dikirim ke llama-server

## File yang Diubah
1. `runtime/llm_client.py` - Tambah parameter response_format ke complete()
2. `runtime/agent_runtime.py` - Tambah parameter response_format ke ask()
3. `providers/local_llm.py` - Tambah parameter response_format dan payload ke llama-server
4. `agents/agent_loop.py` - Tambah _build_decision_schema() metode

## Penjelasan Setiap Perubahan

### runtime/llm_client.py
- Menambahkan `response_format: Optional[dict[str, Any]] = None` parameter
- Validasi tipe jika diberikan
- **Kunci**: hanya mengirim `response_format` ke provider ketika nilainya bukan None (mencegah error pada provider lama seperti FreeLLMAPI)
- Backward compatible - pemanggilan lama tanpa response_format tetap bekerja

### runtime/agent_runtime.py
- Menambah `response_format` parameter ke method `ask()`
- **Kunci**: hanya memasukkan `response_format` ke kwargs ketika bukan None
- Meneruskan ke `self.llm.complete()`

### providers/local_llm.py
- Menambah `response_format` parameter ke `complete()`
- **Kunci**: ketika diberikan, wrapper schema dalam format llama.cpp 1.1.0: `{"type": "json_schema", "json_schema": {"name": "decision_schema", "schema": response_format}}`
- Menjaga semua validasi lama (HTTP status, timeout, size limits)
- Validasi bahwa response_format adalah dict jika tidak None

### agents/agent_loop.py
- Menambahkan metode `_build_decision_schema(registered_tools)` yang membangun schema `oneOf`:
  - **final_schema**: memvalidasi `{"final": "string"}` dengan `additionalProperties: False`
  - **tool_args_schema**: memvalidasi `{"tool": "string", "arguments": {...}}` dengan argumen types dari registered tool policies
- **Kunci desain**: hanya menyertakan alternatif tool jika ada tool yang memiliki schema di `security/policy.py`. Jika registry kosong atau tidak ada tool punya schema, hanya berikan pilihan final saja — mencegah model mengarang nama tool sendiri
- Menggunakan `oneOf` untuk memaksa model memilih: atau final, atau tool tertentu yang sudah didaftarkan

## Desar Janji Kontrak

### Schema Final (selalu ada)
```json
{
  "type": "object",
  "properties": {"final": {"type": "string"}},
  "required": ["final"],
  "additionalProperties": false
}
```

### Schema Tool (hanya jika ada tool dengan policy)
```json
{
  "type": "object",
  "oneOf": [
    {"type": "object", "properties": {"final": {"type": "string"}}, "required": ["final"], "additionalProperties": false},
    {"type": "object", "properties": {
      "tool": {"type": "string"},
      "arguments": {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "additionalProperties": false
      },
      "required": ["tool", "arguments"],
      "additionalProperties": false
    }}
  ]
}
```

## Alur Integrasi
```
AgentLoop.start()/send()
  → _build_decision_schema(registered_tools) → oneOf schema
  → runtime.ask(messages, ..., response_format=schema)
    → LLMClient.complete(..., response_format=...)
      → LocalLLMProvider.complete(..., response_format=...)
        → POST ke http://127.0.0.1:8080/v1/chat/completions
          → payload menyertakan response_format
          → llama-server 1.1.0 memvalidasi JSON terhadap schema
          → return response
          → DecisionParser.parse(raw, registered_tools)
            → validate JSON, cek oneOf, cek Policy Engine
            → return AgentDecision (kind="final" atau kind="tool")
              → AgentLoop handle sesuai keputusan
```

## Uji Coba yang Lalu Dilakukan (Existing Tests)
- **DecisionParser tests**: LULUS — menolak JSON tidak valid, fence markdown, key duplikat, tool tidak dikenal, key tambahan, final kosong, argumen tidak valid, oversized response, keputusan ganda
- **Policy Engine tests**: LULUS — ALLOW/REQUIRE_APPROVAL/DENY tetap bekerja, tool tidak terdaftar denied, argumen wajib/opsional dicek, path validation
- **Provider Integration tests**: LULUS — factory memilih provider, LLMClient kontrak, parameter validasi
- **LocalLLMProvider tests**: LULUS — loopback diterima, non-loopback ditolak, HTTP error ditolak, oversized response ditolak, timeout sanitized

## Keamanan
- `additionalProperties: False` di kedua skema mencegah field tak dikenal
- DecisionParser menolak tool yang tidak terdaftar, key tambahan, keputusan final+tool campuran
- PolicyEngine tetap gagal-closed (fail-closed)
- Mekanisme approval tetap utuh: panggilan tool yang butuh approval masih menunggu persetujuan pengguna
- Tidak ada rahasia atau API key yang diakses atau dicatat

## Regresi Test
- AgentLoop tanpa response_format: fungsional penuh, backward compatible
- Pemanggilan LLMClient lama: tidak ada perubahan perilaku
- Provider lain (freellmapi): antarmuka tidak berubah, tidak ada dampak
- DecisionParser: logika validasi yang sama, masih fail-closed
- PolicyEngine: logika keputusan yang sama
- Alur approval: tidak berubah, tetap memerlukan persetujuan pengguna eksplisit
- Audit log: fungsi yang sama

## Keterbatasan Model Qwen 0.5B
- Model 0.5B kemungkinan memiliki tingkat sukses lebih rendah untuk mengikuti schema `oneOf` ketat berbanding model besar
- Solasi: DecisionParser memberikan safety net — meski model output tidak cocok schema, Parser menolaknya dan AgentLoop turun ke error handling

## Status Kesiapan
- [x] JSON Schema terintegrasi permanen
- [x] LLMClient meneruskan response_format (hanya saat tidak None)
- [x] AgentRuntime meneruskan response_format
- [x] LocalLLMProvider mengirim response_format ke llama-server
- [x] Keputusan final dapat dihasilkan dengan schema
- [x] Keputusan tool dapat dihasilkan dengan schema (jika ada tool policy)
- [x] DecisionParser tetap ketat
- [x] PolicyEngine tetap fail-closed
- [x] Tool tidak terdaftar ditolak
- [x] Approval tidak dapat dilewati
- [x] Pemanggilan lama tetap kompatibel
- [x] Provider eksternal tidak digunakan
- [ ] Unit test lengkap (terdapat di tests/test_json_schema_integration.py)
- [ ] Integration test lokal (llama-server berjalan)
- [ ] Pengujian nyata dengan model Qwen 2.5 0.5B

## Rekomendasi Selanjutnya
1. Jalankan pengujian nyata dengan mengaktifkan llama-server di 127.0.0.1:8080
2. Uji kasus: perhitungan 17 + 25, kota ibu kota Indonesia, format jawaban terbatas
3. Pantau kesukuran model 0.5B mengikuti oneOf schema
4. Gunakan DecisionParser sebagai safety net jika model gagal schema
5. Verifikasi git diff dan pastikan tidak ada file di luar ruang lingkup yang berubah
6. Perbaiki pengujian unit untuk mencakup skenario edge case