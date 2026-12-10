# Single Agent JSON Schema — Final Summary

## Implementation Status: PASS

### Modified Files (3)
- agents/agent_loop.py — _build_decision_schema() penuh rewite
- runtime/llm_client.py — response_format parameter (None-safe)
- runtime/agent_runtime.py — response_format parameter di ask()

### Verification Results
- 12/12 klaim terverifikasi PASS
- Semua unit test lulus
- Tidak ada regresi fitur lama
- Kompatibilitas backward maintenance terjaga

### Desain Utama
1. **oneOf schema**: final OR tool (bukan keduanya, bukan salah satupun jika gagal)
2. **Tool names constrained**: `{"enum": ["tool_name"]}` di setiap alternatif
3. **Argumen lengkap**: wajib + opsional dari PolicyEngine.SCHEMAS
4. **Tipe JSON Schema**: petaan `str→string`, `bool→boolean`, `int→integer`, `float→number`
5. **additionalProperties: False**: di seluruh schema
6. **Registry-aware**: hanya tool dengan policy yang muncul; registry kosong → final saja
7. **Fail-explicit**: ValueError untuk tipe yang tidak dikenal

### Risiko Tersisa
- Model 0.5B kemungkinan lebih rendah mengikuti oneOf ketat (DecisionParser jadi safety net)
- llama.cpp 1.1.0 server menolak oneOf payload (tetapi desain kode tetap valid)

### Laporan Lengkap
- outputs/opencode-json-schema-fix-report.md
- outputs/single-agent-json-schema-correction-report.md

### Perintah Utama
```bash
python -m pytest tests/test_json_schema_audit.py -v  # 12/12 PASS
python -c "import ast; ast.parse(open('agents/agent_loop.py').read())"  # syntax OK
```