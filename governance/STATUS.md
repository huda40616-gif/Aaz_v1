# STATUS — Readiness Matrix

**Versi:** 1.0-draft
**Tanggal:** 2026-12-05
**Status keseluruhan:** **`NOT_READY`**
**Pemilik keputusan:** Owner

---

## Ringkasan

Governance dan keputusan Owner dicatat di working copy terpisah. Namun:

- P-001–P-007 dan G0–G7 telah **diratifikasi Owner** pada 2026-12-05
  (`decisions/RATIFICATION_RECORD.md`).
- D-01–D-12 telah diputuskan pada 2026-12-05; D-05 `DEFERRED`, D-04
  `APPROVED (BERSYARAT)` (`decisions/DECISIONS_RECORD.md`).
- Sebagian prasyarat teknis kini **ada sebagai implementasi + uji unit offline**
  (AgentLoop, Writer, Target ID lock, hash chain, Verifier read-only).
- Enam profil Markdown dan konfigurasi project-local OpenCode v2 telah
  diselaraskan secara statis; 6 pemeriksaan konfigurasi lulus dan suite project
  408 tes `PASS`/2 `SKIP`. Python Multi-Agent memiliki Build proposal-only
  `write_file`; ini belum membuktikan effective permission runtime, CP-C,
  autentikasi Owner, atau penerimaan P-004.
- CP/TC yang membutuhkan lingkungan uji, provider nyata, atau isolasi Executor
  **belum dijalankan**.
- Static review A-03 menemukan gap durable Target ID binding dan
  registry enforcement. Default write kini memakai Writer worker process;
  mutasi langsung FileSystemTools dinonaktifkan;
  Writer mensyaratkan audit intent
  dan melaporkan eksplisit bila audit completion gagal; CP-L belum.
  Detail: `reports/phase-3-write-surface-review.md`.
- Semua gate tetap `OPEN`.

Karena CP/TC, isolasi Executor, serta penerimaan operasional belum terpenuhi,
status keseluruhan tetap **`NOT_READY`**.

## Matriks 14 Prasyarat Wajib

| # | Prasyarat | Status | Artefak/Bukti | Catatan |
|---|---|---|---|---|
| 1 | P-001–P-007 berversi + bukti | `PASS` | `governance/P-00*.md` | `RATIFIED` 2026-12-05; D-xx terpisah |
| 2 | G0–G7 definisi + acceptance criteria | `PASS` | `governance/GATES.md` | `RATIFIED`; gate tetap `OPEN` |
| 3 | Enam agen sesuai desain | `PARTIAL` | `.opencode/agents/`, `opencode.json`, `agents/`, `agents/build.py`, `agents/writer.py`, `reports/role-configuration-2026-12-07.md` | Enam profil project-local dan Build proposal-only; effective permission runtime/CP-C belum diuji |
| 4 | Writer terpisah + CREATE-only | `PARTIAL` | `agents/process_writer.py`, `agents/writer_worker.py`, `runtime/tool_registry.py` | Worker proses terpisah; UID sama, bukan security sandbox |
| 5 | Target ID lock terbukti | `PARTIAL` | `security/target_lock.py`, `tests/test_target_lock.py` | CP-E focused pass; crash-mid-write masih belum |
| 6 | No-overwrite seluruh jalur | `PASS` | `runtime/tool_registry.py`, `tools/filesystem.py`, `tests/test_filesystem.py` | Mutasi langsung FileSystemTools ditolak; 47 tes terarah lulus |
| 7 | Path safety lulus TC-03/TC-04 | `PARTIAL` | `security/path_guard.py` | Uji path/traversal lulus; TC-03/TC-04 belum |
| 8 | Independent Verifier terpisah | `INCONCLUSIVE` | `agents/process_verifier.py`, `agents/verifier_worker.py` | CP-H inconclusive: proses terpisah, UID/filesystem sama |
| 9 | Audit correlation ID + redaction | `FAIL` | `security/audit.py`, `reports/phase-3-cp-evidence.md` | Schema context fields lulus; CP-L fail pada anchor retensi/legacy log |
| 10 | Isolasi Executor terbukti | `NOT_IMPLEMENTED` | — | Belum ada sandbox |
| 11 | Open Decisions terdokumentasi | `PASS` | `governance/OPEN_DECISIONS.md`, `decisions/DECISIONS_RECORD.md` | D-01–D-12 diputuskan; D-05 ditunda |
| 12 | Lingkungan PoC terpisah | `PARTIAL` | `~/agentic-ai-zero-pilot-work` | Working copy ada; lingkungan uji belum |
| 13 | TC-01–TC-12 hasil akurat | `NOT_RUN` | — | Belum dijalankan |
| 14 | Tidak ada gate ditutup tanpa Owner | `VERIFIED` | `GATES.md` | Tidak ada gate ditutup |

## Langkah Berikutnya

1. Owner menandatangani payload anchor audit offline dan menetapkan media
   eksternal terpisah; private key tetap di Owner.
2. Tinjau desain CP-L di `reports/phase-3-cp-l-remediation-design.md`;
   implementasi/test perubahan tetap menunggu otorisasi.
3. Isi `decisions/A05_LINUX_HOST_AUTH_REQUEST.md` untuk host Linux/container,
   instalasi, fixture root, batas resource, dan CP-I; worker subprocess bukan
   sandbox.
4. Pertahankan no-network/no-MCP/no-pilot sampai A-05…A-07 disetujui terpisah.
5. Selesaikan tahap Build proposal-only dan runtime permission/CP-C; validasi
   konfigurasi OpenCode hanya dengan environment terisolasi sesuai AGENTS.md §12.5.

## Phase 0 — Baseline Audit

- Status audit: `PASS (audit selesai)` — bukan penutupan gate.
- Laporan: `governance/PHASE0_BASELINE_AUDIT.md`.
- Temuan kritis: runtime `agents/agent_loop.py` placeholder; import `runtime/cli.py` rusak.
- Task Register: `governance/TASK_REGISTER.md`.

## Phase 1 — Governance Ratification

- Status: `IN_PROGRESS — P-001–P-007 & G0–G7 RATIFIED; D-01–D-12 DECIDED (D-05 DEFERRED)`.
- Laporan: `reports/phase-1-governance-ratification.md`.
- Paket ratifikasi: `decisions/RATIFICATION_PACKET.md`.
- Catatan ratifikasi: `decisions/RATIFICATION_RECORD.md`.
- Catatan keputusan: `decisions/DECISIONS_RECORD.md`.
- Grouping keputusan: `decisions/OPEN_DECISIONS_STATUS.md`.
- B-02…B-12 diselaraskan dengan D-01…D-12; B-01 tetap `PROPOSED`.
- Tindakan berikutnya: selesaikan T-004 dan dokumentasikan change control.

## Phase 4 — Runtime Integrity Recovery

- Status: `IN_PROGRESS — IMPLEMENTASI + UJI UNIT SELESAI`.
- Laporan: `reports/phase-4-runtime-recovery.md`.
- `agents/agent_loop.py` diimplementasikan ulang (649 baris).
- 45 tes relevan `PASS`; import `runtime/cli.py` bersih.
- `T-201` tetap `IN_PROGRESS`: start/stop dengan provider nyata belum diuji.

## Phase 3 — Security Controls

- Status: `IN_PROGRESS — CP-D/E/F focused PASS, CP-L FAIL, CP-H INCONCLUSIVE`.
- Laporan: `reports/phase-3-security-controls.md`.
- Baru: `security/target_lock.py`, `agents/writer.py`.
- Integrasi: default `ToolRegistry` mengirim `write_file` ke `ProcessWriter`
  worker dengan Task ID sebagai Target ID; mutasi langsung
  `FileSystemTools` ditolak.
- Verifier default Orchestrator kini memakai `ProcessVerifier`; worker hanya
  menerima bukti JSON minimal dan berjalan tanpa environment credentials.
  Ini pemisahan proses, bukan sandbox OS (UID/akses filesystem masih sama).
- Diperluas: `security/audit.py` (hash chain + correlation ID),
  `agents/verifier.py` (read-only + validasi rantai).
- Integrasi ProcessWriter/ProcessVerifier diuji dengan tes terarah `PASS`.
  Retest gabungan terbaru: 139 tes terarah Writer/filesystem/lock/runtime,
  AgentLoop/JSON-schema/Verifier/audit `PASS`.
- Gate G3/G4/G5 tetap `OPEN`.
- Pemeriksaan konfigurasi role 2026-12-07: enam profil dan config statis
  `PASS` (6 tes); Build 4 dan orchestration 11 tes `PASS`; suite 408 `PASS`,
  2 `SKIP`; tidak mengubah status CP-H/CP-I/CP-L atau readiness.

## Catatan

Dokumen ini **bukan** penutupan gate dan **bukan** bukti implementasi.
Status `PARTIAL` berarti komponen/uji sebagian ada, bukan penerimaan
operasional.
