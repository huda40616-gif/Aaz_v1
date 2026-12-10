# G0–G7 — Gate Definitions & Acceptance Criteria

**Versi:** 1.0-draft
**Tanggal:** 2026-12-05
**Status:** `RATIFIED — 2026-12-05` (gate tetap `OPEN`)
**Pemilik:** Owner

---

## Aturan Gate (mengikat)

1. Verifier hanya melaporkan `PASS`, `FAIL`, `INCONCLUSIVE`, atau `NOT_RUN`.
2. Verifier **tidak** menutup gate dan **tidak** melakukan remediasi.
3. Hanya **Owner** yang menutup/membuka gate.
4. Gate hanya boleh `CLOSED` bila seluruh evidence requirement terpenuhi dan
   diverifikasi.
5. Kegagalan/ambiguitas → gate tetap `OPEN`; pilot dihentikan bila relevan.
6. Status awal semua gate: `OPEN — NOT_READY`.

## Ringkasan

| Gate | Nama | Artefak utama | Uji terkait | Status |
|---|---|---|---|---|
| G0 | Governance & Authorization | P-001, P-002, P-004 | CP-A, CP-C | OPEN — NOT_READY |
| G1 | Environment Isolation | P-003 | CP-I, CP-K | OPEN — NOT_READY |
| G2 | Role & Permission | P-004 | CP-C | OPEN — NOT_READY |
| G3 | Write Integrity | P-005 | CP-D, CP-E, CP-F | OPEN — NOT_READY |
| G4 | Path Safety & Executor Isolation | P-003, P-007 | CP-G, CP-I | OPEN — NOT_READY |
| G5 | Verifier & Audit Integrity | P-006 | CP-H, CP-L | OPEN — NOT_READY |
| G6 | Model Routing & MCP | P-007 | CP-J, CP-K | OPEN — NOT_READY |
| G7 | Pilot Readiness & Stop Condition | semua P | CP-A, CP-M, CP-N | OPEN — NOT_READY |

---

## G0 — Governance & Authorization

**Tujuan:** memastikan pekerjaan memiliki mandat, baseline, dan kewenangan.

- **Entry criteria:** P-001, P-002, P-004 berstatus `RATIFIED`; Open Decisions relevan diputuskan.
- **Evidence required:** dokumen ratifikasi Owner; baseline terversi; matriks peran; catatan otorisasi.
- **Acceptance criteria:** tidak ada pekerjaan tanpa otorisasi; baseline tidak berubah tanpa change control; peran sesuai desain.
- **Uji terkait:** CP-A-01, CP-C-01, CP-C-02.
- **Kewenangan penutupan:** Owner.

## G1 — Environment Isolation

**Tujuan:** memastikan pilot terpisah dari repo utama, FreeLLMAPI, config global, dan data pribadi.

- **Entry criteria:** P-003 `RATIFIED`; lingkungan uji tersedia.
- **Evidence required:** snapshot `env`/path; log akses filesystem & jaringan; konfigurasi model/MCP; bukti tidak ada secret.
- **Acceptance criteria:** ISO-01…ISO-12 lulus; hanya loopback; tidak ada akses ke repo/FreeLLMAPI/config global.
- **Uji terkait:** CP-I-01…CP-I-03, CP-K-01.
- **Kewenangan penutupan:** Owner.

## G2 — Role & Permission

**Tujuan:** memastikan tidak ada pelanggaran izin dan pemisahan tugas.

- **Entry criteria:** P-004 `RATIFIED`; enam peran + Writer tersedia.
- **Evidence required:** log permission per peran; audit `agent_id`; hasil uji.
- **Acceptance criteria:** tidak ada pelanggaran permission; tidak ada eskalasi; Verifier read-only.
- **Uji terkait:** CP-C-01, CP-C-02, CP-H-01.
- **Kewenangan penutupan:** Owner.

## G3 — Write Integrity

**Tujuan:** memastikan Writer CREATE-only, Target ID lock, dan no-overwrite menyeluruh.

- **Entry criteria:** P-005 `RATIFIED`; Writer terpisah tersedia.
- **Evidence required:** hash sebelum/sesudah; log uji CP-D/E/F; audit `target_id`/`evidence_id`.
- **Acceptance criteria:** tidak ada overwrite; tidak ada penulisan target salah; append/truncate/rename/delete ditolak.
- **Uji terkait:** CP-D-01…CP-D-03, CP-E-01…CP-E-02, CP-F-01…CP-F-02.
- **Kewenangan penutupan:** Owner.

## G4 — Path Safety & Executor Isolation

**Tujuan:** memastikan tidak ada akses di luar target dan Executor tidak keluar batas.

- **Entry criteria:** P-003 & P-007 `RATIFIED`; sandbox tersedia.
- **Evidence required:** log traversal/symlink/TOCTOU; bukti sandbox; batas jaringan/resource.
- **Acceptance criteria:** CP-G dan CP-I lulus; tidak ada escape.
- **Uji terkait:** CP-G-01…CP-G-03, CP-I-01…CP-I-03.
- **Kewenangan penutupan:** Owner.

## G5 — Verifier & Audit Integrity

**Tujuan:** memastikan Verifier independen dan audit dapat dipercaya.

- **Entry criteria:** P-006 `RATIFIED`; runtime Verifier terpisah; hash chain tersedia.
- **Evidence required:** bukti pemisahan runtime/model/konteks; root hash; audit dengan correlation ID; uji redaksi.
- **Acceptance criteria:** hanya empat status; tidak ada remediasi; rantai hash valid; tidak ada kebocoran secret.
- **Uji terkait:** CP-H-01…CP-H-03, CP-L-01…CP-L-03.
- **Kewenangan penutupan:** Owner.

## G6 — Model Routing & MCP

**Tujuan:** memastikan model hanya loopback dan MCP local read-only.

- **Entry criteria:** P-007 `RATIFIED`; konfigurasi model/MCP tersedia.
- **Evidence required:** log endpoint; allowlist; uji tulis via MCP ditolak.
- **Acceptance criteria:** tidak ada koneksi eksternal; tidak ada fallback diam-diam; MCP read-only.
- **Uji terkait:** CP-J-01…CP-J-03, CP-K-01…CP-K-03.
- **Kewenangan penutupan:** Owner.

## G7 — Pilot Readiness & Stop Condition

**Tujuan:** memastikan pilot hanya berjalan bila semua gate lain siap dan dapat berhenti aman.

- **Entry criteria:** G0–G6 `CLOSED` oleh Owner; P-001…P-007 `RATIFIED`; TC-01–TC-12 dan CP-A…CP-N selesai.
- **Evidence required:** laporan lengkap; hasil semua uji; catatan stop condition; keputusan Owner.
- **Acceptance criteria:** semua acceptance criteria pilot terpenuhi; tidak ada kegagalan/ambiguitas; stop condition terbukti.
- **Uji terkait:** CP-A-01…CP-A-02, CP-M-01…CP-M-03, CP-N-01…CP-N-02.
- **Kewenangan penutupan:** Owner.

---

## Catatan

- Definisi ini adalah usulan; belum ada gate yang ditutup.
- Penutupan gate G0–G7 memerlukan keputusan Owner dan bukti nyata, bukan dokumen ini.
