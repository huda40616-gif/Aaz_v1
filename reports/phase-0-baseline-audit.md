# Phase 0 — Baseline Audit

**Tanggal:** 2026-12-05
**Repo yang diaudit:** `~/agentic-ai-zero` (read-only)
**Working copy laporan:** `~/agentic-ai-zero-pilot-work`
**Status Phase 0:** `NOT_READY`
**Status audit:** selesai (read-only)

---

## 1. Phase ID

Phase 0 — Baseline Audit

## 2. Tujuan

Mengetahui kondisi aktual proyek sebelum perubahan: struktur, konfigurasi,
agent, runtime, Writer, Executor, Verifier, audit, dependensi, risiko, dan
blocker.

## 3. Kondisi Awal

- Stage A sebelumnya: `NOT_READY`.
- PoC/implementasi/instalasi/produksi: `NOT_AUTHORIZED`.
- Governance draft sudah dibuat di working copy, belum diratifikasi Owner.
- Runtime utama diduga rusak (temuan awal TAHAP 3).

## 4. Pekerjaan yang Dilakukan

1. Audit struktur repositori dan status Git.
2. Audit dokumentasi (`README.md`, `docs/*`).
3. Audit runtime dan entry point (`agents/agent_loop.py`, `runtime/cli.py`).
4. Audit enam peran dan kontrak agen.
5. Audit Writer dan seluruh jalur penulisan (`tools/filesystem.py`).
6. Audit Executor dan isolasi.
7. Audit Verifier dan independensi.
8. Audit logging/audit (`security/audit.py`, `logs/audit.jsonl`).
9. Audit konfigurasi (`opencode.json`, `.opencode/agents`, `.gitignore`, `pyproject.toml`).
10. Audit provider/router (`providers/*`, `router/*`).
11. Verifikasi versi runtime aktual.
12. Identifikasi dependensi, risiko, dan blocker.

## 5. File yang Diperiksa

- Git: `HEAD`, `status`, `ls-files`, `log`
- `README.md`, `docs/architecture.md`, `docs/development-roadmap.md`, `docs/f11-security.md`
- `agents/agent_loop.py`, `agents/models.py`, `agents/contracts.py`, `agents/orchestrator.py`, `agents/planner.py`, `agents/executor.py`, `agents/verifier.py`, `agents/researcher.py`, `agents/reviewer.py`
- `runtime/cli.py`, `runtime/agent_runtime.py`, `runtime/config.py`, `runtime/persistence.py`, `runtime/task_manager.py`, `runtime/tool_registry.py`, `runtime/llm_client.py`
- `security/policy.py`, `security/approval.py`, `security/audit.py`, `security/path_guard.py`, `security/redaction.py`
- `tools/filesystem.py`
- `providers/factory.py`, `providers/freellmapi.py`, `providers/local_llm.py`, `providers/registry.py`
- `router/circuit_breaker.py`, `router/smart_router.py`, `router/retry_controller.py`, `router/cooldown_manager.py`
- `opencode.json`, `.opencode/agents/`, `.gitignore`, `pyproject.toml`
- `logs/audit.jsonl`
- Lingkungan: Python, Node, npm, Git, clang, ffmpeg, `uname -m`

## 6. File yang Dibuat atau Diubah

Dibuat (working copy):
- `reports/phase-0-baseline-audit.md` (laporan ini)

Sudah ada sebelumnya (working copy):
- `governance/P-001` … `P-007`, `GATES.md`, `OPEN_DECISIONS.md`, `TASK_REGISTER.md`, `STATUS.md`, `MANIFEST.sha256`

Tidak diubah:
- `~/agentic-ai-zero` (HEAD `97cd294`; 120 untracked/modified tetap).

## 7. Keputusan yang Dibutuhkan

1. Lokasi resmi artefak `reports/` dan `governance/` — working copy atau `~/agentic-ai-zero`.
2. Ratifikasi P-001–P-007 dan G0–G7.
3. Keputusan D-01–D-12 (Open Decisions).
4. Otorisasi perubahan kode untuk Phase 4 (`T-201`, `T-202`).
5. Otorisasi implementasi Phase 3 (Writer, Target ID Lock, path safety, isolasi Executor, Verifier, audit).
6. Otorisasi terpisah untuk instalasi/jaringan/MCP/pilot.

## 8. Test Results

| Item | Status |
|---|---|
| Unit/integration/E2E | `NOT_RUN` |
| TC-01–TC-12 | `NOT_RUN` |
| CP-A…CP-N | `NOT_RUN` |
| Verifikasi integritas artefak | `PASS` (`sha256sum -c`) |

Catatan: `NOT_RUN` berarti belum dijalankan, bukan lulus.

## 9. Bukti

- Laporan ini + `governance/PHASE0_BASELINE_AUDIT.md`.
- Status Git: `HEAD 97cd294`, 1 commit, 10 tracked, 120 untracked/modified.
- `agents/agent_loop.py` = 32 byte, isi `[BACKUP OF agents/agent_loop.py]`.
- `runtime/cli.py:7` mengimpor `AgentLoop`.
- `tools/filesystem.py:301` memakai `os.replace` di `edit_file`.
- `logs/audit.jsonl`: `target_id/evidence_id/gate_id/agent_id` = 0.
- `opencode.json` gitignored (`.gitignore:16`).
- `pyproject.toml`: `dependencies = []`.
- Test: 41 file, 497 fungsi/kelas (belum dijalankan).
- `MANIFEST.sha256` terverifikasi.

## 10. Risiko

| ID | Risiko | Severity |
|---|---|---|
| F-01 | Runtime inti rusak (`agent_loop.py` placeholder, import `cli.py` gagal) | Critical |
| F-02 | Writer tidak ada | High |
| F-03 | Target ID Lock tidak ada | High |
| F-04 | `edit_file` dapat menimpa | High |
| F-05 | Audit tanpa correlation ID & hash chain | High |
| F-06 | Executor tanpa isolasi | High |
| F-07 | Enam peran tidak sesuai desain (Build/Explore tidak ada) | High |
| F-08 | Verifier belum terpisah runtime/model/konteks | Medium |
| F-09 | `opencode.json` gitignored | Medium |
| F-10 | Dokumentasi mengklaim fase selesai padahal runtime rusak | Medium |
| F-11 | MCP belum ada | Medium |
| F-12 | TOCTOU risiko sisa | Medium |

## 11. Blocker

| ID | Blocker | Task |
|---|---|---|
| B-01 | Runtime inti rusak | T-201, T-202 |
| B-02 | Writer & Target ID Lock tidak ada | T-101, T-102 |
| B-03 | No-overwrite belum menyeluruh | T-103 |
| B-04 | Audit belum dapat diaudit penuh | T-105 |
| B-05 | Executor belum terisolasi | T-107 |
| B-06 | Peran belum sesuai desain | T-106 |
| B-07 | Verifier belum independen | T-104 |
| B-08 | Baseline Git tidak memadai | T-000 |
| B-09 | MCP belum ada | T-601 |
| B-10 | Governance belum diratifikasi | T-001–T-004 |

## 12. Gate Status

| Gate | Status |
|---|---|
| G0 Governance & Authorization | `OPEN — NOT_READY` |
| G1 Environment Isolation | `OPEN — NOT_READY` |
| G2 Role & Permission | `OPEN — NOT_READY` |
| G3 Write Integrity | `OPEN — NOT_READY` |
| G4 Path Safety & Executor Isolation | `OPEN — NOT_READY` |
| G5 Verifier & Audit Integrity | `OPEN — NOT_READY` |
| G6 Model Routing & MCP | `OPEN — NOT_READY` |
| G7 Pilot Readiness & Stop Condition | `OPEN — NOT_READY` |

Tidak ada gate ditutup. Penutupan gate: `OWNER ONLY`.

## 13. Rekomendasi Fase Berikutnya

Urutan berprioritas (sesuai instruksi Owner):

1. **Phase 1 — Governance Ratification** (T-001–T-004): ratifikasi P-001–P-007,
   G0–G7, dan keputusan D-01–D-12.
2. **Phase 4 — Runtime Integrity Recovery** (T-201/T-202): pulihkan
   `agents/agent_loop.py`, perbaiki import `runtime/cli.py`, tambah regression test.
   Memerlukan otorisasi perubahan kode.
3. **Phase 3 — Security-Critical Implementation** (T-101–T-107): Writer
   CREATE-only, Target ID Lock, no-overwrite menyeluruh, path safety, isolasi
   Executor, Independent Verifier, audit hash chain. Phase 2 (desain implementasi)
   diselesaikan sebelum atau paralel dengan Phase 3.

Jangan lanjut ke Phase 3 sebelum Phase 1 dan Phase 4 memenuhi kriteria gate.

---

## Lampiran A — Status Aktual Phase 1, 3, 4

| Phase | Status aktual | Alasan |
|---|---|---|
| Phase 1 — Governance Ratification | `IN_PROGRESS` | Artefak draft ada; belum diratifikasi Owner |
| Phase 3 — Security-Critical Implementation | `NOT_STARTED` | Writer/Target lock/audit hash chain belum ada; butuh otorisasi |
| Phase 4 — Runtime Integrity Recovery | `BLOCKED` | `agent_loop.py` placeholder; butuh otorisasi perubahan kode |

## Lampiran B — Dependensi Utama

```
T-000 (baseline)
  └─ T-001..T-004 (governance)
       ├─ T-201..T-203 (runtime)
       ├─ T-101..T-107 (security core)
       │    └─ T-501 (TC-01..TC-12)
       ├─ T-401 (isolated env)
       └─ T-601..T-602 (integration)
              └─ T-701 (pilot)
                   └─ T-801..T-901 (final verify & Owner acceptance)
```

## Lampiran C — Catatan Konflik Lokasi

Instruksi terbaru menyebut working directory `~/agentic-ai-zero` dan output
`reports/phase-0-baseline-audit.md`. Namun keputusan Owner sebelumnya
menetapkan **working copy terpisah** agar repositori audit tidak berubah.
Laporan ini disimpan di working copy. Jika Owner ingin laporan/artefak juga
disalin ke `~/agentic-ai-zero`, perlu keputusan eksplisit karena itu mengubah
repositori audit.
