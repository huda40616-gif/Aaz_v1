# Agentic AI Zero — Independent Audit: Single Agent JSON Schema Integration

- Tanggal: 2026-12-03
- Peran: auditor independen (verifikasi + perbaikan terbatas yang telah diotorisasi owner dalam ruang lingkup JSON Schema Single Agent)
- Ruang lingkup: `AgentLoop → AgentRuntime → LLMClient → LocalLLMProvider → llama-server → DecisionParser`
- Laporan ini **baru**; laporan lama tidak ditimpa.
- Prinsip: klaim tidak dianggap lulus sampai diperiksa dan diuji sendiri. Status gate hanya memakai PASS / FAIL / INCONCLUSIVE / NOT_RUN.

---

## 1. Executive Summary

Integrasi constrained generation JSON Schema untuk Single Agent **ada dan berfungsi secara struktural** pada rantai yang diaudit. Schema keputusan dibangun sebagai `oneOf` (final + satu alternatif per tool yang terdaftar dan punya policy), memakai `enum` untuk nama tool, `required` yang akurat, dan `additionalProperties: false`. `DecisionParser` tetap menjadi lapisan validasi independen yang fail-closed.

Satu bug nyata ditemukan dan diperbaiki: `runtime/agent_runtime.py` memakai `Optional[...]` pada parameter `response_format` tetapi tidak mengimpor `Optional`. Pada Python 3.14 ini tidak menggagalkan import (anotasi lazy, PEP 649), tetapi membuat `inspect.signature(AgentRuntime.ask)` dan `typing.get_type_hints(AgentRuntime.ask)` melempar `NameError`. Bug ini tidak memutus alur runtime utama karena `_supports_response_format()` mengintrospeksi `provider.complete`, bukan `AgentRuntime.ask`; namun ia merusak kontrak introspeksi dan merupakan bagian dari klaim integrasi. Perbaikan satu baris + test regresi ditambahkan, dan seluruh test dalam ruang lingkup lulus.

**Verdict ruang lingkup ini: PASS WITH WARNINGS.**
Gate G1, G2 (terbatas), G5 (terbatas), G6 = PASS. G3 dan G4 **tidak dijalankan ulang** pada sesi ini sehingga berstatus NOT_RUN/INCONCLUSIVE; stabilitas end-to-end llama-server belum boleh diklaim PASS.

---

## 2. Audit Scope

### Termasuk
- Pembangunan schema di `agents/agent_loop.py` (`_build_decision_schema`).
- Penerusan `response_format` di `AgentRuntime.ask` dan `LLMClient.complete`.
- Pembentukan payload `response_format` di `LocalLLMProvider.complete`.
- Validasi keputusan independen di `security/decision_parser.py` dan `security/policy.py`.
- Unit/integration test yang relevan (Mock, tanpa tool nyata).
- Perbaikan bug kecil yang terkonfirmasi + test regresi.

### Tidak termasuk (tidak dijalankan / di luar izin)
- Phase 3C/3D/3E/3F, Multi-Agent, API eksternal, model baru, package baru.
- `resume()` dengan alur approval nyata, shell action/tool nyata, auto-approval.
- Full test suite (risiko menyentuh CLI/database/workspace di luar ruang lingkup).
- G3/G4 inference nyata ke llama-server pada sesi ini.
- Membaca `.env`, API key/token, `freellmapi-secret-plan.json`, kredensial OpenClaw, `opencode.json`, atau environment mentah.

---

## 3. Files Inspected

| File | Bagian yang diperiksa |
|---|---|
| `agents/agent_loop.py` | `__init__` (70–96), `_build_decision_schema` (194–298), `_continue` (317–421), `resume` (423–487) |
| `runtime/agent_runtime.py` | import (6), `ask` (107–151), `__init__` (36–79) |
| `runtime/llm_client.py` | `_supports_response_format` (9–25), `complete` (44–85) |
| `providers/local_llm.py` | `complete` (63–166), payload `response_format` (110–121), timeout (128–132, 154–155) |
| `providers/freellmapi.py` | `complete` (31–38) — provider lama tanpa `response_format` |
| `security/decision_parser.py` | `parse` (40–103) |
| `security/policy.py` | `SCHEMAS` (26+) dan `evaluate` |
| `runtime/tool_registry.py` | registrasi/daftar tool |
| `tests/test_json_schema_audit.py` | 20 test + subtest |
| `tests/test_json_schema_integration.py` | 15 test |
| `tests/test_local_llm.py` | 16 test |
| `tests/test_local_llm_annotation.py` | regresi anotasi provider |
| `tests/test_decision_parser.py`, `tests/test_policy.py` | regresi keamanan |
| `tests/test_agent_loop.py` | 10 test; 8 dijalankan, 2 resume dikecualikan |
| `tests/test_agent_llm.py`, `tests/test_provider_integration.py` | kompatibilitas runtime/provider |
| `outputs/single-agent-json-schema-implementation-report.md` | klaim implementasi |
| `outputs/single-agent-json-schema-correction-report.md` | klaim koreksi + tabel PASS |
| `outputs/claude-json-schema-final-report.md` | laporan gate lama (untuk konteks, bukan bukti baru) |

Tidak ada file sensitif yang dibaca.

---

## 4. Confirmed Findings

### F-01 — `Optional` tidak diimpor di `runtime/agent_runtime.py` (Low) — **SUDAH DIPERBAIKI**

**Lokasi:** `runtime/agent_runtime.py:6` (import) dan `runtime/agent_runtime.py:112` (pemakaian).

**Bukti sebelum perbaikan** (`python -c "import typing, runtime.agent_runtime as m; print(typing.get_type_hints(m.AgentRuntime.ask))"`):

```text
Traceback (most recent call last):
  ...
  File ".../runtime/agent_runtime.py", line 112, in __annotate__
    response_format: Optional[dict[str, Any]] = None,
                     ^^^^^^^^
NameError: name 'Optional' is not defined
```

Probe yang sama juga menunjukkan:

```text
=== inspect.signature(AgentRuntime.ask) ===
NameError: name 'Optional' is not defined
=== typing.get_type_hints(AgentRuntime.ask) ===
NameError: name 'Optional' is not defined
```

**Dampak:** pada Python 3.14 (PEP 649) modul tetap bisa diimpor dan alur runtime normal tetap berjalan, karena anotasi dievaluasi lazy dan tidak ada kode produksi yang mengintrospeksi `AgentRuntime.ask`. Namun setiap tooling/validasi yang memanggil `inspect.signature`/`get_type_hints` pada method tersebut gagal. Ini cacat kontrak integrasi, bukan kegagalan runtime langsung.

**Perbaikan (diff):**

```diff
-from typing import Any
+from typing import Any, Optional
```

**Test regresi baru:** `tests/test_agent_runtime_annotation.py`
- `test_ask_signature_annotation_resolves`
- `test_ask_type_hints_resolve`

**Bukti sesudah perbaikan:**

```text
$ python -c "import typing, runtime.agent_runtime as m; print(typing.get_type_hints(m.AgentRuntime.ask))"
{'messages': list[dict[str, typing.Any]], 'temperature': <class 'float'>, 'max_tokens': <class 'int'>, 'response_format': dict[str, typing.Any] | None}
```

```text
$ python -m pytest tests/test_agent_runtime_annotation.py -v
tests/test_agent_runtime_annotation.py::AgentRuntimeAnnotationTests::test_ask_signature_annotation_resolves PASSED
tests/test_agent_runtime_annotation.py::AgentRuntimeAnnotationTests::test_ask_type_hints_resolve PASSED
2 passed in 0.22s
```

---

## 5. Potential Risks / Observations

### P-01 — `_supports_response_format` tidak menangani `NameError` (Low)
`runtime/llm_client.py:12` memanggil `inspect.signature(provider.complete)` dan hanya menangkap `(TypeError, ValueError, AttributeError)`. Jika sebuah provider kustom mengalami masalah anotasi seperti F-01, `NameError` akan lolos dan muncul sebagai error mentah, bukan `ValueError` yang ramah atau `False`. Provider yang dipakai saat ini (`LocalLLMProvider`, `FreeLLMAPI`) tidak terpengaruh. Rekomendasi: tangkap `NameError` atau gunakan mode anotasi yang aman.

### P-02 — Schema root hanya berisi `oneOf` (Low)
`_build_decision_schema()` mengembalikan `{"oneOf": [...]}` tanpa `"type": "object"` di root. Setiap cabang `oneOf` sudah `"type": "object"` dan `additionalProperties: false`, sehingga objek dengan field tak dikenal tetap gagal di semua cabang. Bukti G3 lama menyatakan schema `final`/`oneOf` diterima llama-server. Risiko rendah; rekomendasi opsional: tambahkan `"type": "object"` di root untuk kompatibilitas validator ketat.

### P-03 — Kestabilan end-to-end G4 belum terbukti ulang (Medium, verifikasi)
G4 historis tidak konsisten (cold start pernah `0/3`, uji varians `12/15`, sesi instrumentasi terakhir `3/3 completed`). Sesi ini tidak menjalankan G4. Stabilitas constrained generation pada model nyata belum boleh diklaim PASS.

### P-04 — Dua test `resume()` tetap NOT_RUN (Low, izin owner)
`tests/test_agent_loop.py::test_approved_write_executes_then_completes` dan `test_wrong_approval_id_does_not_execute` memanggil `resume()` dan tetap dikecualikan. Secara statis `resume()` memanggil `_continue()` (baris 487) sehingga schema tetap dibangun pada jalur resume, tetapi belum diverifikasi runtime dengan approval nyata.

### P-05 — Paritas schema vs parser bergantung pada policy yang sama (Low)
`_build_decision_schema` membaca `self.runtime.policy.SCHEMAS`, sedangkan `DecisionParser` memakai `self.policy`. Default `AgentLoop` meneruskan `runtime.policy` yang sama (baris 77–79), sehingga paritas terjaga. Jika pemanggil menyuntikkan `DecisionParser` dengan policy berbeda, schema dan validasi bisa menyimpang. Rekomendasi: dokumentasikan/assert paritas.

---

## 6. Security Review

- **Fail-closed:** `PolicyEngine.evaluate` menolak tool tanpa schema/tak terdaftar; `DecisionParser` menolak tool tak dikenal, key tambahan, key duplikat, keputusan campuran `tool`+`final`, JSON malformed, dan argumen wajib hilang (terverifikasi oleh test).
- **Schema ketat:** `additionalProperties: false` pada root cabang dan pada `arguments`; nama tool dibatasi `enum: [tool_name]`; `required` hanya berisi argumen wajib.
- **Tidak ada eksekusi tool nyata** selama test: handler memakai `Mock`/temp dir; schema tidak mengeksekusi apa pun.
- **Approval tidak dilewati:** `write_file` tetap `REQUIRE_APPROVAL`; tidak ada auto-approval yang diuji/diubah.
- **Data dilindungi:** `data/agentic_ai_zero.sqlite3`, `workspace/cli-test.txt`, `workspace/test-tmp/f11_benchmark.py`, `logs/audit.jsonl` tidak berubah (mtime & ukuran identik; audit log tetap 45 baris / 8722 byte).
- **Rahasia:** tidak ada `.env`, token, `freellmapi-secret-plan.json`, `opencode.json`, atau environment mentah yang dibaca/ditampilkan.

---

## 7. Integration Review

Rantai yang diverifikasi secara statis dan dengan probe payload:

```text
AgentLoop._continue
  → _build_decision_schema(registry.list_tools())         # oneOf final + tool
  → AgentRuntime.ask(response_format=schema)              # teruskan bila bukan None
    → LLMClient.complete(response_format=...)             # validasi tipe + dukungan provider
      → LocalLLMProvider.complete(response_format=...)    # bungkus format OpenAI
        → POST 127.0.0.1/v1/chat/completions
  → DecisionParser.parse(raw, registered_tools)           # validasi independen
```

Payload outbound yang tertangkap (Mock HTTP, tanpa jaringan):

```json
{
  "type": "json_schema",
  "json_schema": {
    "name": "decision_schema",
    "schema": {
      "oneOf": [
        {
          "type": "object",
          "properties": {"final": {"type": "string"}},
          "required": ["final"],
          "additionalProperties": false
        }
      ]
    }
  }
}
```

Contoh schema yang dibangun untuk registry `read_file`, `list_directory`, `write_file` (diringkas): `oneOf` berisi final + 3 alternatif tool; `list_directory` tidak punya `required` pada `arguments` (karena tidak ada argumen wajib); `read_file` mewajibkan `path`; `write_file` mewajibkan `path` dan `content`; semua memakai `enum` dan `additionalProperties: false`.

Kompatibilitas mundur terverifikasi: bila `response_format is None`, keyword tidak dikirim ke provider (test `test_ask_response_format_none_filtered`, `test_response_format_none_filtered`, `test_claim_10_provider_lama_tanpa_schema`). Provider lama tanpa dukungan schema ditolak eksplisit sebelum request (test `test_claim_11_provider_tidak_dukung`).

---

## 8. Test Coverage

Perintah dan hasil mentah:

```text
$ PYTHONDONTWRITEBYTECODE=1 python -m pytest \
    tests/test_agent_runtime_annotation.py \
    tests/test_json_schema_audit.py \
    tests/test_json_schema_integration.py \
    tests/test_local_llm.py \
    tests/test_local_llm_annotation.py \
    tests/test_decision_parser.py \
    tests/test_policy.py \
    tests/test_agent_llm.py \
    tests/test_provider_integration.py \
    tests/test_agent_loop.py \
    -q -p no:cacheprovider \
    -k "not approved_write_executes_then_completes and not wrong_approval_id_does_not_execute"

99 passed, 2 deselected, 31 subtests passed in 0.95s
```

Rincian kontribusi (dari sesi berjalan):

| Modul | Hasil |
|---|---|
| `test_json_schema_audit.py` | 20 passed (+ subtest) |
| `test_json_schema_integration.py` | 15 passed |
| `test_local_llm.py` | 16 passed |
| `test_local_llm_annotation.py` | 1 passed |
| `test_decision_parser.py` | 13 passed |
| `test_policy.py` | 17 passed |
| `test_agent_llm.py` | 1 passed |
| `test_provider_integration.py` | 6 passed |
| `test_agent_loop.py` | 8 passed, 2 deselected |
| `test_agent_runtime_annotation.py` (baru) | 2 passed |
| **Total** | **101 terkumpul; 99 passed, 2 deselected, 31 subtests** |

Tidak dijalankan (NOT_RUN):
- Full `pytest tests/` (di luar ruang lingkup; berisiko menyentuh CLI/DB/workspace).
- Dua test `resume()` (dilarang owner).
- G3/G4 inference nyata ke llama-server.

---

## 9. Gate Status (G1–G6)

| Gate | Status | Bukti / batasan |
|---|---|---|
| G1 — audit kode & dokumen | **PASS** | Seluruh file rantai JSON Schema dibaca (lihat §3); laporan implementasi & koreksi dibandingkan dengan kode aktual. |
| G2 — unit / compatibility / integrasi | **PASS (terbatas)** | `99 passed, 2 deselected, 31 subtests passed`; hanya modul dalam ruang lingkup. 2 test `resume()` = NOT_RUN. Full suite tidak dijalankan. |
| G3 — loopback llama-server | **NOT_RUN** | Tidak dijalankan ulang sesi ini. Bukti lama `9/9 HTTP 200`, schema `final`/`oneOf` valid — historis, bukan bukti sesi ini. |
| G4 — end-to-end AgentLoop → llama-server | **INCONCLUSIVE** | Tidak dijalankan sesi ini. Historis tidak konsisten (cold start gagal; sesi instrumentasi 3/3). Tidak boleh PASS. |
| G5 — security regression | **PASS (terbatas)** | Test keamanan JSON Schema/DecisionParser/PolicyEngine lulus (bagian dari 99). Tidak mengklaim G5 seluruh proyek. |
| G6 — laporan dengan bukti mentah | **PASS** | Laporan ini memuat perintah dan output mentah. |

---

## 10. Limitations

- Semua pengujian memakai Mock provider/HTTP dan handler tool `Mock`/temp; bukan inferensi model nyata.
- G3/G4 tidak dijalankan ulang; kesimpulan end-to-end bergantung pada bukti historis yang tidak konsisten.
- Dua test `resume()` tidak dijalankan karena larangan owner.
- Repositori tidak memiliki baseline Git untuk file ini (semua `??`), sehingga verifikasi perubahan dilakukan lewat inspeksi langsung dan diff yang dicatat, bukan `git diff`.
- Audit tidak menjalankan full suite untuk menghindari efek samping di luar ruang lingkup.

---

## 11. Recommended Fixes

1. **Diterapkan:** impor `Optional` di `runtime/agent_runtime.py` + test regresi `tests/test_agent_runtime_annotation.py`.
2. **Disarankan:** tangkap `NameError` (atau gunakan mode anotasi aman) di `_supports_response_format` (`runtime/llm_client.py:12`) agar provider dengan anotasi rusak tidak menghasilkan error mentah.
3. **Opsional:** tambahkan `"type": "object"` di root schema keputusan untuk kompatibilitas validator ketat.
4. **Disarankan:** tambahkan test/assert paritas `AgentLoop.runtime.policy` ↔ `DecisionParser.policy`.
5. **Verifikasi lanjutan:** jalankan G3/G4 terkontrol saat stabilitas server terkonfirmasi, dan jalankan dua test `resume()` bila owner mengizinkan.

---

## 12. Verification Plan

```text
# 1. Anotasi AgentRuntime.ask
python -c "import typing, runtime.agent_runtime as m; print(typing.get_type_hints(m.AgentRuntime.ask))"

# 2. Regresi fokus
python -m pytest tests/test_agent_runtime_annotation.py -v

# 3. Suite ruang lingkup
python -m pytest tests/test_json_schema_audit.py tests/test_json_schema_integration.py \
  tests/test_local_llm.py tests/test_local_llm_annotation.py tests/test_decision_parser.py \
  tests/test_policy.py tests/test_agent_llm.py tests/test_provider_integration.py \
  tests/test_agent_loop.py -q -k "not approved_write_executes_then_completes and not wrong_approval_id_does_not_execute"

# 4. (Opsional, hanya bila server stabil) G3/G4 loopback terkontrol
```

---

## 13. Final Verdict

**PASS WITH WARNINGS** — untuk ruang lingkup integrasi JSON Schema / constrained generation Single Agent.

- Integrasi schema → payload → parser terbukti secara struktural dan lulus 99 test dalam ruang lingkup.
- Satu cacat nyata (F-01) ditemukan dan diperbaiki dengan test regresi.
- Peringatan: G3/G4 end-to-end belum diverifikasi ulang dan historis G4 tidak stabil; dua test `resume()` NOT_RUN. Karena itu, klaim kestabilan end-to-end pada model nyata **belum** boleh dinaikkan menjadi PASS.
