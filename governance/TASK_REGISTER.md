# Task Register — Program Penyelesaian Agentic AI Zero

**Versi:** 1.0-draft
**Tanggal:** 2026-12-05
**Status:** `DRAFT — PENDING OWNER`
**Pemilik:** Owner
**Sumber:** Master Program (Phase 0–11)

---

## 1. Aturan Task

1. Setiap pekerjaan wajib memiliki **Task ID** dan **Target ID**.
2. Satu task = satu target; dilarang memperluas scope.
3. Tidak ada perubahan di luar Task ID yang tercatat.
4. Setiap task harus memiliki acceptance criteria dan evidence requirement.
5. Task yang memerlukan instalasi/jaringan/MCP/produksi diberi tanda
   `AUTH_REQUIRED` dan tidak boleh dijalankan tanpa persetujuan Owner.
6. Status task hanya dari: `NOT_STARTED`, `IN_PROGRESS`, `BLOCKED`, `PASS`,
   `FAIL`, `INCONCLUSIVE`, `NOT_RUN`, `OWNER_ACCEPTED`.
7. `OWNER_ACCEPTED` hanya setelah penerimaan eksplisit Owner.
8. Task Register bukan bukti implementasi dan tidak menutup gate.

## 2. Status Saat Ini

- **Proyek:** `NOT_READY`
- **Phase 0 — Baseline Audit:** `PASS (audit selesai)`
- **Phase 1 — Governance Formalization:** `IN_PROGRESS` (P/G ratified; D-01–D-12 decided, D-05 deferred; T-004 remains)
- **Phase 3 — Security Controls:** `IN_PROGRESS` (CP-L fail; CP-D/E/F focused pass; CP-H inconclusive)
- **Phase 4 — Runtime Integrity Recovery:** `IN_PROGRESS` (AgentLoop dipulihkan; start/stop nyata belum)
- **Phase 2, 5–11:** `NOT_STARTED` / `BLOCKED`

## 3. Register Task

| Task ID | Phase | Judul | Target ID | Dependency | Auth | Acceptance criteria | Gate | Status |
|---|---|---|---|---|---|---|---|---|
| T-000 | 0 | Baseline audit repositori/runtime/keamanan | TGT-AUDIT-REPO | — | Read-only | Laporan + findings + blocker | G0 | `PASS` |
| T-001 | 1 | Ratifikasi P-001–P-007 | TGT-GOV-P | T-000 | Owner | Dokumen `RATIFIED` + tanda tangan Owner | G0 | `PASS` |
| T-002 | 1 | Ratifikasi definisi G0–G7 | TGT-GOV-G | T-001 | Owner | GATES.md `RATIFIED` | G0 | `PASS` |
| T-003 | 1 | Putuskan Open Decisions D-01–D-12 | TGT-GOV-D | T-001 | Owner | Semua D-xx `APPROVE/REJECT/DEFER` | G0 | `PASS` |
| T-004 | 1 | Task Register, approval matrix, evidence requirements | TGT-GOV-T | T-001 | Owner | Register disetujui | G0 | `IN_PROGRESS` |
| T-101 | 3 | Writer CREATE-only (service terpisah) | TGT-WRITER | T-001, T-003 | AUTH_REQUIRED | CP-D lulus; tanpa overwrite | G3 | `PASS` |
| T-102 | 3 | Target ID lock | TGT-TARGET-LOCK | T-101 | AUTH_REQUIRED | CP-E lulus | G3 | `PASS` |
| T-103 | 3 | No-overwrite seluruh jalur (termasuk `edit_file`) | TGT-WRITE-ALL | T-101 | AUTH_REQUIRED | CP-F lulus | G3 | `PASS` |
| T-104 | 3 | Independent Verifier (runtime/model/konteks terpisah) | TGT-VERIFIER | T-001 | AUTH_REQUIRED | CP-H lulus | G5 | `INCONCLUSIVE` |
| T-105 | 3 | Audit hash chain + correlation ID + redaksi | TGT-AUDIT | T-001 | AUTH_REQUIRED | CP-L lulus | G5 | `FAIL` |
| T-106 | 3 | Finalisasi enam peran (Build/Explore/Writer mapping) | TGT-ROLES | T-003 | ROLE-02 build / A-03 offline | Enam profil + mapping Runtime; CP-C lulus; Writer terpisah | G2 | `IN_PROGRESS` |
| T-107 | 5 | Isolasi Executor (container/proot) | TGT-EXEC-ISO | T-001 | AUTH_REQUIRED | CP-I lulus atau batas diterima Owner | G4 | `BLOCKED` |
| T-201 | 4 | Pulihkan/implementasikan `agents/agent_loop.py` | TGT-RUNTIME-LOOP | T-001 | AUTH_REQUIRED | Runtime start/stop valid | G7 | `IN_PROGRESS` |
| T-202 | 4 | Perbaiki import `runtime/cli.py` | TGT-RUNTIME-CLI | T-201 | AUTH_REQUIRED | CLI import bersih | G7 | `PASS` |
| T-203 | 4 | Error handling, agent identity, permission enforcement | TGT-RUNTIME-ERR | T-201 | AUTH_REQUIRED | CP-M/CP-C lulus | G2/G7 | `NOT_STARTED` |
| T-301 | 5 | Path safety: symlink + TOCTOU | TGT-PATH | T-001 | AUTH_REQUIRED | CP-G lulus | G4 | `NOT_STARTED` |
| T-302 | 5 | Secret management & redaksi teruji | TGT-SECRET | T-105 | AUTH_REQUIRED | Tidak ada kebocoran | G5 | `NOT_STARTED` |
| T-401 | 6 | Lingkungan uji terisolasi | TGT-ENV-ISO | T-001, T-107 | AUTH_REQUIRED | ISO-01…ISO-12 lulus | G1 | `BLOCKED` |
| T-501 | 7 | TC-01–TC-12 | TGT-TEST-TC | T-101…T-107, T-201, T-401 | AUTH_REQUIRED | Semua hasil akurat | G0–G7 | `NOT_STARTED` |
| T-601 | 8 | Integrasi OpenCode + MCP allowlist | TGT-MCP | T-501 | AUTH_REQUIRED (MCP) | CP-J lulus | G6 | `NOT_STARTED` |
| T-602 | 8 | Integrasi FreeLLMAPI + lokal fallback | TGT-MODEL | T-501 | AUTH_REQUIRED (network) | CP-K lulus | G6 | `NOT_STARTED` |
| T-701 | 9 | Controlled Pilot (1 Task/1 Target/1 env) | TGT-PILOT | T-501, T-601, T-602 | Owner | CP-A…CP-N lulus | G7 | `NOT_STARTED` |
| T-801 | 10 | Independent final verification | TGT-FINAL-VERIFY | T-701 | Owner | Laporan independen | G7 | `NOT_STARTED` |
| T-901 | 11 | Owner acceptance | TGT-OWNER-ACCEPT | T-801 | Owner | Penerimaan operasional eksplisit | G7 | `NOT_STARTED` |

## 4. Evidence Requirement per Fase

| Fase | Bukti minimum |
|---|---|
| 0 | Laporan audit + findings + blocker |
| 1 | Dokumen `RATIFIED` + keputusan Owner |
| 2 | Arsitektur final + permission matrix + threat model |
| 3 | Kode + uji CP-D/E/F/H/L |
| 4 | Runtime start/stop + import bersih |
| 5 | Uji CP-G/I + redaksi |
| 6 | Snapshot isolasi + log akses |
| 7 | TC-01–TC-12 + CP-A…CP-N |
| 8 | Log MCP/model + allowlist |
| 9 | Bukti pilot + keputusan gate |
| 10 | Audit independen |
| 11 | Penerimaan Owner |

## 5. Authorization Queue (butuh keputusan Owner)

| ID | Tindakan | Risiko | Target | Status |
|---|---|---|---|---|
| A-01 | Ratifikasi P-001–P-007 & G0–G7 | Rendah | governance | `DONE — 2026-12-05 (catatan: decisions/RATIFICATION_RECORD.md)` |
| A-02 | Putuskan D-01–D-12 | Rendah | governance | `DONE — 2026-12-05 (D-05 DEFER; record: decisions/DECISIONS_RECORD.md)` |
| A-03 | Implementasi Writer/Target lock/hash chain/Verifier (offline) | Sedang | kode | `APPROVED — offline working-copy scope; CP/gate tetap PENDING` |
| A-04 | Isolasi Executor + lingkungan uji | Sedang | runtime | `PENDING` |
| A-05 | Instalasi paket & akses jaringan | Tinggi | sistem | `PENDING` |
| A-06 | Aktivasi MCP | Tinggi | integrasi | `PENDING` |
| A-07 | Controlled Pilot | Tinggi | pilot | `PENDING` |
| A-08 | Rollback | Tinggi | pemulihan | `PENDING` |

## 6. Catatan

- Task berstatus `BLOCKED` tidak boleh dikerjakan sebelum dependency-nya selesai.
- Task `AUTH_REQUIRED` tidak boleh dimulai tanpa persetujuan tertulis.
- Register ini akan diperbarui setelah setiap task; hash dicatat di `MANIFEST.sha256`.

## 7. Progress Log

| Tanggal | Task | Bukti | Status |
|---|---|---|---|
| 2026-12-05 | T-001 | Owner menyetujui P-001–P-007; `decisions/RATIFICATION_RECORD.md` | `PASS` |
| 2026-12-05 | T-002 | Owner menyetujui G0–G7; `GATES.md` `RATIFIED`; gate tetap `OPEN` | `PASS` |
| 2026-12-05 | T-003 | Owner memutuskan D-01–D-12; 11 `APPROVED`, D-05 `DEFERRED`; `decisions/DECISIONS_RECORD.md` | `PASS` |
| 2026-12-05 | T-201 | `agents/agent_loop.py` (649 baris); 45 tes relevan `PASS` | `IN_PROGRESS` |
| 2026-12-05 | T-202 | Import `runtime.cli` bersih; `AgentLoop` terimpor | `PASS` |
| 2026-12-05 | T-101 | Writer melalui worker subprocess; focused CP-D tests `PASS`; worker same UID (bukan sandbox) | `PASS` |
| 2026-12-05 | T-102 | Tes lock terarah dan restart replay `PASS`; CP-E focused behavior `PASS` | `PASS` |
| 2026-12-05 | T-103 | CP-F remediation: direct FileSystemTools write/edit/create-directory disabled; 47 focused tests `PASS` | `PASS` |
| 2026-12-05 | T-104 | 8 tes proses/hash chain `PASS`; CP-H `INCONCLUSIVE` (UID/filesystem sama) | `INCONCLUSIVE` |
| 2026-12-05 | T-105 | 139 tes terarah `PASS`; CP-L `FAIL` (retention menghapus anchor lama; legacy log belum dimigrasi) | `FAIL` |
| 2026-12-05 | T-102/T-103/T-105 | Static review menemukan binding lock proses-lokal, edit API tersisa, registry injection, dan audit Writer fail-open; `reports/phase-3-write-surface-review.md` | `IN_PROGRESS` |
| 2026-12-05 | T-105 | Writer mewajibkan audit intent; audit completion gagal menghasilkan error eksplisit tanpa rollback; uji terarah 31 + 53 `PASS` | `PASS` (unit evidence) |
| 2026-12-05 | T-101…T-105 | CP evidence after remediations: D/E/F focused `PASS`, L `FAIL`, H `INCONCLUSIVE`; `reports/phase-3-cp-evidence.md` | `IN_PROGRESS` |
| 2026-12-05 | T-105 | Audit event context fields + `entry_hash` alias; 139 tes terarah `PASS`; CP-L tetap `FAIL` karena no external anchor/legacy log handling | `FAIL` |
| 2026-12-06 | T-105 | Anchor intake/readonly loader; 25 audit/anchor tests `PASS`; owner-signed artifact dan signature verification pending | `FAIL` |
| 2026-12-06 | T-107/T-401 | Owner memilih Linux container host untuk desain A-04; A-05/host/fixture authorization belum ada | `BLOCKED` |
| 2026-12-06 | T-105 | CP-L root cause/retention/history design dan CP-L-01…08 test plan ditulis; implementasi belum diotorisasi | `IN_PROGRESS` |
| 2026-12-06 | T-104/T-107 | CP-H isolation design/test plan dan A-05 authorization request disiapkan; host belum disetup | `BLOCKED` |
| 2026-12-06 | T-104/T-105/T-107/T-401 | Read-only checkpoint/A-05 review, CP-L/H remediation design, dan blocker report; CP-I tetap `NOT_RUN` | `IN_PROGRESS` |
| 2026-12-05 | T-107/T-401 | A-04 design/readiness report dibuat; menunggu pilihan target dan otorisasi | `BLOCKED` |
| 2026-12-07 | T-106 | Enam profil Markdown + project-local OpenCode v2 config; Build proposal-only untuk `write_file`; focused Build 4 + orchestration 11 `PASS`; suite 408 `PASS` / 2 `SKIP`; effective permission runtime dan CP-C belum | `IN_PROGRESS` |

Catatan status:

- `IN_PROGRESS` berarti implementasi + uji unit ada, tetapi acceptance criteria
  CP/TC dan/atau penerimaan Owner belum terpenuhi.
- `T-202` `PASS` hanya untuk acceptance "CLI import bersih"; bukan penutupan G7.
- Writer pada default `AgentRuntime` memakai Task ID sebagai Target ID; ini
  belum membuktikan seluruh jalur penulisan aplikasi/CLI hanya melalui Writer.
- ProcessVerifier memisahkan proses dan konteks/model; ini bukan sandbox OS
  karena worker masih berjalan dengan UID dan akses filesystem yang sama.
- Ratifikasi T-001/T-002 dicatat sebagai keputusan Owner melalui sesi OpenCode.
  Tidak ada tanda tangan kriptografis; identitas legal tidak dicatat. Bila
  diperlukan, Owner dapat menambahkan tanda tangan PGP pada paket ratifikasi.
- `T-003` `PASS` hanya untuk pencatatan keputusan D-01–D-12; D-05 tetap ditunda.
- Tidak ada gate yang ditutup oleh progress log ini.
- Bukti konfigurasi role: `reports/role-configuration-2026-12-07.md`.
  Pemeriksaan yang lulus bersifat statis; bukan bukti effective permission
  runtime OpenCode, inference lokal, CP-C, atau pemenuhan P-004. Build Python
  hanya menghasilkan metadata proposal CREATE dan tidak menulis file.
