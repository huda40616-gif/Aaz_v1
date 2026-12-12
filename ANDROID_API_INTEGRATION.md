<!-- Remediasi 2026-12-12, basis audit 1a34a794, branch integration/android-termux-gateway. Tanpa secret. -->

# Integrasi API AAZ

Basis gateway http://127.0.0.1:3002, semua endpoint kecuali GET /v1/health wajib Authorization: Bearer <token gateway>.
- POST /v1/tasks {goal, department?, action?} -> COMPLETED / WAITING_APPROVAL+approval / REJECTED
- GET /v1/tasks/{id}; GET /v1/status?probe=1; GET /v1/departments; GET /v1/workers
- GET /v1/approvals?status=pending; POST /v1/approvals/{id}/decision {decision}
- GET /v1/audit; GET /v1/audit/verify
- POST /v1/device/register; GET /v1/device/status; POST/GET /v1/device/actions; GET /v1/device/actions/next; POST /v1/device/actions/{id}/result
- AI: FreeLLMAPI http://127.0.0.1:3001/v1 -> llama.cpp http://127.0.0.1:8080/v1 Qwen2.5-3B lokal, timeout localhost >=300 dtk. Gateway deterministik bukan LLM; jawaban AI dari FreeLLMAPI setelah task gateway lolos policy.
- Error: 401/403 tidak di-retry; pesan jelas; fallback langsung hanya chat biasa bertanda jelas.
