# Ratification Packet — Phase 1

**Versi:** 1.0-draft
**Tanggal:** 2026-12-05
**Untuk:** Owner
**Status:** `RATIFIED — GOVERNANCE/DESIGN ONLY (2026-12-05)`

---

## Instruksi

1. Tandai setiap item: `APPROVE`, `REJECT`, atau `DEFER`.
2. Isi tanggal dan identitas.
3. Ratifikasi ini **hanya** untuk governance/desain.
4. Ratifikasi **tidak** memberi izin implementasi, instalasi, pengujian,
   jaringan, MCP, pilot, atau akses produksi. Itu memerlukan otorisasi terpisah
   (lihat Bagian D).

---

## A. Dokumen Governance (P-001 … P-007)

| ID | Dokumen | Keputusan |
|---|---|---|
| P-001 | Governance Mandate & Authority | **[x] APPROVE** |
| P-002 | Design Baseline Freeze | **[x] APPROVE** |
| P-003 | Environment Isolation Standard | **[x] APPROVE** |
| P-004 | Role & Permission Model | **[x] APPROVE** |
| P-005 | Write Integrity Standard | **[x] APPROVE** |
| P-006 | Verification & Audit Integrity | **[x] APPROVE** |
| P-007 | Execution Safety Standard | **[x] APPROVE** |

## B. Gate Definitions (G0 … G7)

| Gate | Nama | Keputusan |
|---|---|---|
| G0 | Governance & Authorization | **[x] APPROVE** |
| G1 | Environment Isolation | **[x] APPROVE** |
| G2 | Role & Permission | **[x] APPROVE** |
| G3 | Write Integrity | **[x] APPROVE** |
| G4 | Path Safety & Executor Isolation | **[x] APPROVE** |
| G5 | Verifier & Audit Integrity | **[x] APPROVE** |
| G6 | Model Routing & MCP | **[x] APPROVE** |
| G7 | Pilot Readiness & Stop Condition | **[x] APPROVE** |

## C. Open Decisions (D-01 … D-12)

| ID | Keputusan | Rekomendasi | Keputusan Owner |
|---|---|---|---|
| D-01 | Coding runtime | OpenCode kandidat, bukan sandbox | **[x] APPROVE** |
| D-02 | MCP | Local-only, read-only, allowlist | **[x] APPROVE** |
| D-03 | Router model | FreeLLMAPI kandidat | **[x] APPROVE** |
| D-04 | Fallback lokal | llama.cpp + Qwen2.5 0.5B | **[x] APPROVE (BERSYARAT)** |
| D-05 | LangGraph | Tunda | **[x] DEFER** |
| D-06 | Writer | Service terpisah, CREATE-only | **[x] APPROVE** |
| D-07 | Verifier | Terpisah runtime/model/konteks | **[x] APPROVE** |
| D-08 | Platform | Tablet-only default | **[x] APPROVE** |
| D-09 | OpenClaw | Di luar cakupan | **[x] APPROVE** |
| D-10 | Batas pilot | 1 Task/1 Target/1 target/1 env | **[x] APPROVE** |
| D-11 | Instalasi/jaringan | Tidak diizinkan sampai otorisasi | **[x] APPROVE** |
| D-12 | Ratifikasi gate | Setelah bukti; Owner-only | **[x] APPROVE** |

> **Catatan:** D-01 … D-12 diputuskan pada 2026-12-05 dan dicatat di
> `decisions/DECISIONS_RECORD.md`. Keputusan ini tidak memberi izin
> instalasi/jaringan/MCP/pilot/rollback/produksi dan tidak menutup gate.

## D. Authorization Queue (terpisah dari ratifikasi)

| ID | Tindakan | Keputusan |
|---|---|---|
| A-03 | Implementasi offline Writer/runtime + uji unit terarah dalam working copy; CP/gate terpisah | **[x] APPROVE (OFFLINE SCOPE)** |
| A-04 | Isolasi Executor + lingkungan uji | [ ] APPROVE  [ ] REJECT  [ ] DEFER |
| A-05 | Instalasi paket & akses jaringan | [ ] APPROVE  [ ] REJECT  [ ] DEFER |
| A-06 | Aktivasi MCP | [ ] APPROVE  [ ] REJECT  [ ] DEFER |
| A-07 | Controlled Pilot | [ ] APPROVE  [ ] REJECT  [ ] DEFER |
| A-08 | Rollback | [ ] APPROVE  [ ] REJECT  [ ] DEFER |

## E. Tanda Tangan Owner

```
Nama/Identitas : Owner (via sesi OpenCode; identitas legal tidak dicatat)
Tanggal        : 2026-12-05
Keputusan akhir: RATIFIED — P-001–P-007, G0–G7; D-01–D-12 diputuskan
Catatan        : D-05 DEFERRED; sisanya APPROVED (D-04 bersyarat).
                 A-03 disetujui terpisah hanya untuk implementasi offline
                 working-copy + uji unit terarah; CP/gate tetap pending.
                 Tidak ada izin instalasi/jaringan/MCP/pilot/rollback/
                 produksi atau pengujian eksternal.
```

## F. Efek Ratifikasi

- P-001…P-007 berubah status menjadi `RATIFIED`.
- G0–G7 menjadi definisi resmi; gate tetap `OPEN` sampai bukti lengkap.
- D-xx yang `APPROVE` menjadi bagian baseline.
- Tidak ada gate yang otomatis tertutup.
