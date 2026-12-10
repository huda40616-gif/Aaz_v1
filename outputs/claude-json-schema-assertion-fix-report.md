# Laporan Perbaikan Assertion JSON Schema — Agentic AI Zero

Tanggal: 2026-12-03
Ruang lingkup: hanya `tests/test_json_schema_audit.py`.
Kode produksi (`agents/*`, `runtime/*`, `providers/*`, `security/*`) tidak diubah.

## 1. Ringkasan

Assertion pada klaim 1, klaim 2, D1 `required_hilang`, dan D1 `tool_tidak_dikenal` disesuaikan dengan bentuk schema tingkat atas yang disepakati, yaitu `{"oneOf": [...]}` tanpa key `"type"`. Perubahan hanya menyentuh test; tidak ada perubahan perilaku kode.

Hasil nyata setelah perubahan:

- `tests/test_json_schema_audit.py`: **16 passed**.
- `tests/test_json_schema_integration.py`: **5 failed, 10 passed** (tidak diubah; kegagalan lama di luar ruang lingkup).

Tidak ada test di luar empat test target yang berubah status menjadi gagal.

## 2. Diff Assertion

Backup: `~/backup-json-schema/test_json_schema_audit.before-assert-fix.py`.

```diff
44,49c44,55
<         self.assertIn("type", schema)
<         self.assertIn("properties", schema)
<         self.assertIn("final", schema["properties"])
<         self.assertEqual(schema["properties"]["final"]["type"], "string")
<         self.assertEqual(schema["required"], ["final"])
<         self.assertFalse(schema["additionalProperties"])
---
>         # Bentuk tingkat atas yang disepakati: {"oneOf": [...]} tanpa "type".
>         self.assertIn("oneOf", schema)
>         self.assertNotIn("type", schema)
>         # Alternatif pertama harus schema final.
>         final_schema = schema["oneOf"][0]
>         self.assertEqual(final_schema["type"], "object")
>         self.assertIn("final", final_schema["properties"])
>         self.assertEqual(
>             final_schema["properties"]["final"]["type"], "string"
>         )
>         self.assertEqual(final_schema["required"], ["final"])
>         self.assertFalse(final_schema["additionalProperties"])
54,55c60,67
<         # unknown_tool tidak punya schema di policy, jadi hanya final
<         self.assertIn("type", schema)
---
>         # unknown_tool tidak punya schema di policy, jadi hanya final.
>         self.assertIn("oneOf", schema)
>         self.assertEqual(len(schema["oneOf"]), 1)
>         final_schema = schema["oneOf"][0]
>         self.assertIn("final", final_schema["properties"])
>         self.assertEqual(final_schema["required"], ["final"])
>         self.assertFalse(final_schema["additionalProperties"])
>         self.assertNotIn("unknown_tool", str(schema))
213,216c225,232
<         with self.assertRaises(ValueError) as ctx:
<             self.loop._build_decision_schema(registered_tools=[])
<         # Harus raise ValueError karena tipe tidak dikenal saat build schema
<         # (tergantung implementasi, kemungkinan hanya return final-only)
---
>         # Tool tak dikenal diabaikan, konsisten dengan klaim 2 (bukan ValueError).
>         schema = self.loop._build_decision_schema(
>             registered_tools=["unknown_tool"]
>         )
>         self.assertNotIn("unknown_tool", str(schema))
>         self.assertIn("oneOf", schema)
>         self.assertEqual(len(schema["oneOf"]), 1)
>         self.assertIn("final", schema["oneOf"][0]["properties"])
222c238,242
<         self.assertIn("type", schema)
---
>         self.assertIn("oneOf", schema)
>         final_schema = schema["oneOf"][0]
>         self.assertIn("final", final_schema["properties"])
>         self.assertEqual(final_schema["required"], ["final"])
>         self.assertFalse(final_schema["additionalProperties"])
```

Penjelasan per perubahan:

- **Klaim 1**: memeriksa `schema["oneOf"][0]` (alternatif final), bukan key tingkat atas. Tetap memeriksa `final` ada, tipenya `"string"`, `required == ["final"]`, dan `additionalProperties` false. Ditambah `assertNotIn("type", schema)` untuk mengunci desain tingkat atas yang disepakati.
- **Klaim 2**: memeriksa hanya ada satu alternatif (final), `required == ["final"]`, `additionalProperties` false, dan `"unknown_tool"` tidak muncul di schema.
- **D1 `required_hilang`**: memakai registry kosong dan memeriksa alternatif final secara penuh (`final`, `required ["final"]`, `additionalProperties` false).
- **D1 `tool_tidak_dikenal`**: tidak lagi mengharapkan `ValueError`. Sekarang memakai `registered_tools=["unknown_tool"]`, memastikan tool itu tidak muncul, dan schema hanya berisi alternatif final.

## 3. Output Pytest Asli

### 3.1 `python -m pytest tests/test_json_schema_audit.py -v 2>&1 | tail -40`

```text
platform android -- Python 3.14.10, pytest-9.2.0, pluggy-1.7.0
collected 16 items
tests/test_json_schema_audit.py::TestJSaaS::test_claim_10_provider_lama_tanpa_schema PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_11_provider_tidak_dukung PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_1_schema_ada PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_2_tool_tidak_terdaftar PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_3_tool_dengan_policy PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_4_nama_tool_dibatasi PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_5_argumen_wajib PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_6_argumen_opsional PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_7_tipe_json_valid PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_8_tambahan_ditolak PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_claim_9_registry_kosong PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_d1_required_hilang PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_d1_respons_bukan_json PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_d1_schema_kosong PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_d1_tipe_tidak_dikenal PASSED
tests/test_json_schema_audit.py::TestJSaaS::test_d1_tool_tidak_dikenal PASSED

============================== 16 passed in 0.21s ==============================
```

### 3.2 `python -m pytest tests/test_json_schema_integration.py -q 2>&1 | tail -8`

```text
tests/test_json_schema_integration.py:91: TypeError
FAILED tests/test_json_schema_integration.py::TestAgentRuntimeResponseFormat::test_ask_response_format_none_filtered
FAILED tests/test_json_schema_integration.py::TestAgentRuntimeResponseFormat::test_ask_without_response_format_compatible
FAILED tests/test_json_schema_integration.py::TestAgentLoopSchema::test_schema_tool_fallback_when_no_policy
FAILED tests/test_json_schema_integration.py::TestAgentLoopSchema::test_schema_with_empty_registry
FAILED tests/test_json_schema_integration.py::TestAgentLoopSchema::test_schema_with_tool_having_policy
5 failed, 10 passed in 0.56s
```

File integration tidak diedit. Kegagalan ini sudah ada sebelum perubahan assertion dan berada di luar ruang lingkup.

### 3.3 `git status --short agents/ runtime/ providers/ security/ | head`

```text
?? agents/
?? providers/
?? runtime/
?? security/
```

Fakta: direktori-direktori sumber tidak dilacak Git pada repo ini, sehingga status menampilkan `??` dan bukan bukti modifikasi. Bukti bahwa kode produksi tidak berubah adalah tidak adanya operasi edit pada file tersebut; satu-satunya diff yang dibuat adalah diff assertion pada `tests/test_json_schema_audit.py` (bagian 2).

## 4. Status per Klaim (1–11 dan D1)

Label: PASS = ada output lulus; FAIL = ada output gagal; INCONCLUSIVE = bukti tidak cukup; NOT_RUN = tidak dijalankan.

| Klaim / Test | Status | Bukti |
|---|---|---|
| 1. Schema final selalu ada (`test_claim_1_schema_ada`) | PASS | PASSED; `oneOf[0]` dicek: `final`, `required ["final"]`, `additionalProperties false`, top-level tanpa `type`. |
| 2. Tool tidak terdaftar tidak muncul (`test_claim_2_tool_tidak_terdaftar`) | PASS | PASSED; `len(oneOf)==1`, `unknown_tool` tidak ada di `str(schema)`. |
| 3. Tool tanpa policy tidak muncul (`test_claim_3_tool_dengan_policy`) | PASS | PASSED. |
| 4. Nama tool dibatasi (`test_claim_4_nama_tool_dibatasi`) | PASS | PASSED (`enum`). |
| 5. Argumen wajib ada (`test_claim_5_argumen_wajib`) | PASS | PASSED; `required == ["path"]`. |
| 6. Argumen opsional ada (`test_claim_6_argumen_opsional`) | PASS | PASSED. |
| 7. Tipe JSON Schema valid (`test_claim_7_tipe_json_valid`) | PASS | PASSED. |
| 8. Additional properties ditolak (`test_claim_8_tambahan_ditolak`) | PASS | PASSED. |
| 9. Registry kosong hanya final (`test_claim_9_registry_kosong`) | PASS | PASSED. |
| 10. Provider lama tanpa schema (`test_claim_10_provider_lama_tanpa_schema`) | PASS | PASSED (dari sesi sebelumnya, tidak diubah di sesi ini). |
| 11. Provider tanpa dukungan dilempar eksplisit (`test_claim_11_provider_tidak_dukung`) | PASS | PASSED (dari sesi sebelumnya, tidak diubah di sesi ini). |
| D1 `required_hilang` | PASS | PASSED; alternatif final lengkap dicek. |
| D1 `tool_tidak_dikenal` | PASS | PASSED; tool diabaikan, schema final-only. |
| D1 `tipe_tidak_dikenal` | PASS | PASSED; tipe `object` yang tak terpetakan memicu `ValueError`. |
| D1 `schema_kosong` | PASS (assertion lemah) | PASSED; hanya `assertIsInstance(schema, dict)`. |
| D1 `respons_bukan_json` | PASS | PASSED; `DecisionParser.parse("sampah", ...)` memicu `JSONParserError`. |

## 5. Catatan Kekuatan Assertion D1

### 5.1 `test_d1_schema_kosong`

Isi saat ini:

```python
def test_d1_schema_kosong(self):
    schema = self.loop._build_decision_schema(registered_tools=[])
    self.assertIsInstance(schema, dict)
```

Yang benar-benar diuji: hanya bahwa hasilnya sebuah `dict`. Assertion ini **lemah** karena tidak memeriksa `oneOf`, alternatif final, `required ["final"]`, maupun `additionalProperties`. Test bisa tetap lulus meski schema final rusak, selama hasilnya masih `dict`. Sesuai instruksi, **tidak diubah** pada sesi ini; ditandai sebagai kandidat penguatan.

### 5.2 `test_d1_tipe_tidak_dikenal`

Isi saat ini menyisipkan `weird_tool` dengan `required {"x": object}` lalu mengharapkan `ValueError`.

Yang benar-benar diuji: pemetaan tipe Python tak dikenal (`object` tidak ada di `_PYTYPE_TO_JSONSCHEMA`) memicu `ValueError` saat membangun schema. Assertion ini cukup bermakna untuk perilaku fail-closed. Keterbatasan: hanya memeriksa tipe exception, bukan pesan atau nama argumen/tool di dalamnya. Tidak diubah.

## 6. Risiko Tersisa

1. **`test_d1_schema_kosong` terlalu lemah** (hanya `dict`); belum mengunci struktur final.
2. **`tests/test_json_schema_integration.py` masih 5 gagal** karena `AgentRuntime.__init__()` tidak menerima `policy` pada jalur test tersebut. Di luar ruang lingkup dan tidak diperbaiki.
3. **File sumber tidak dilacak Git**, sehingga `git status`/`git diff` tidak dapat menjadi bukti perubahan; bukti mengandalkan backup.
4. **Kompatibilitas `oneOf` dengan llama-server belum diuji ulang** pada sesi ini.
5. **Laporan OpenCode lama mengklaim 12/12 PASS** dan tidak sesuai dengan kondisi nyata; klaim itu tidak valid dan tidak dipakai sebagai bukti. Laporan lama tidak ditimpa/dipindahkan.
6. **Beberapa test memutasi `self.policy.SCHEMAS`**; aman karena `setUp` membuat `PolicyEngine()` baru per test, tetapi menjadi catatan jika pola ini dipakai ulang di test yang berbagi state.

## 7. Kesimpulan

Perubahan assertion pada klaim 1, klaim 2, D1 `required_hilang`, dan D1 `tool_tidak_dikenal` berhasil membuat seluruh 16 test audit lulus, tanpa mengubah kode produksi dan tanpa melonggarkan pemeriksaan inti (`required ["final"]`, `additionalProperties false`, dan ketiadaan tool tak dikenal). Keterbatasan assertion `test_d1_schema_kosong` dicatat sebagai risiko, bukan diperbaiki pada sesi ini.
