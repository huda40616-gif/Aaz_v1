# Open Decisions — Status & Grouping

**Versi:** 1.1
**Tanggal:** 2026-12-05
**Status:** `DECIDED (2026-12-05) — 11 APPROVED, 1 DEFERRED`
**Sumber:** `governance/OPEN_DECISIONS.md`

---

## 1. Ringkasan

| Kategori | Jumlah | ID |
|---|---|---|
| Diputuskan Owner | 12 | D-01 … D-12 |
| — `APPROVED` | 11 | D-01, D-02, D-03, D-04, D-06, D-07, D-08, D-09, D-10, D-11, D-12 |
| — `DEFERRED` | 1 | D-05 |
| Belum diputuskan | 0 | — |
| Konflik yang perlu dicatat | 4 | C-01 … C-04 (telah diselesaikan/ditangani) |
| Tidak relevan lagi | 0 | — |

Keputusan Owner tercatat di `decisions/DECISIONS_RECORD.md`. Keputusan ini
menetapkan arah governance/desain dan **tidak** memberi izin instalasi,
jaringan, MCP, pilot, rollback, atau akses produksi.

## 2. Grouping

### 2.1 Sudah Diputuskan Owner

`APPROVED`: D-01, D-02, D-03, D-04 (bersyarat), D-06, D-07, D-08, D-09,
D-10, D-11, D-12.

`DEFERRED`: D-05.

### 2.2 Belum Diputuskan

Tidak ada.

### 2.3 Bertentangan / Perlu Klarifikasi

| ID | Konflik | Penjelasan | Rekomendasi |
|---|---|---|---|
| C-01 | `P-002` B-xx dan register D-xx berbeda status | Keputusan ganda/ketidakselarasan baseline | Diselesaikan 2026-12-05: D-xx dicatat pada `DECISIONS_RECORD.md`; P-002 diperbarui, D-04 bersyarat dan D-05 ditunda |
| C-02 | D-01 (OpenCode bukan sandbox) vs P-007 EX-01 (isolasi Executor) | OpenCode tidak boleh dijadikan isolasi | Tambahkan lapisan isolasi terpisah; D-01 hanya untuk runtime koding |
| C-03 | D-11 (instalasi/jaringan perlu otorisasi terpisah) vs Phase 8 integrasi | Integrasi butuh akses | Ditangani: keputusan D-11 menegaskan otorisasi terpisah; belum mengizinkan akses sekarang |
| C-04 | D-08 (tablet-only) vs opsi server Linux | Dua platform | Tablet-only default; server hanya setelah persetujuan terpisah |

### 2.4 Tidak Relevan Lagi

Tidak ada. D-05 (LangGraph) tetap relevan sebagai penundaan, bukan usang.

## 3. Keputusan per Item

| ID | Keputusan | Status | Catatan |
|---|---|---|---|
| D-01 | Coding runtime | `APPROVED` | OpenCode bukan sandbox; isolasi terpisah |
| D-02 | MCP | `APPROVED` | Local-only, read-only, allowlist; default nonaktif |
| D-03 | Router model | `APPROVED` | FreeLLMAPI kandidat; pilot default lokal |
| D-04 | Fallback lokal | `APPROVED (BERSYARAT)` | Provenance/checksum GGUF wajib diverifikasi |
| D-05 | LangGraph | `DEFERRED` | Ditunda |
| D-06 | Writer | `APPROVED` | Service terpisah, CREATE-only |
| D-07 | Verifier | `APPROVED` | Terpisah runtime/model/konteks |
| D-08 | Platform | `APPROVED` | Tablet-only default; server opsional |
| D-09 | OpenClaw | `APPROVED` | Di luar cakupan |
| D-10 | Batas pilot | `APPROVED` | 1 Task/1 Target/1 env |
| D-11 | Instalasi/jaringan | `APPROVED` | Tetap butuh otorisasi terpisah |
| D-12 | Ratifikasi gate | `APPROVED` | Setelah bukti; Owner-only |

## 4. Referensi Keputusan

Catatan lengkap: `decisions/DECISIONS_RECORD.md`.

## 5. Catatan

- Keputusan tidak menutup gate dan tidak memberi izin instalasi, jaringan,
  MCP, pilot, rollback, atau akses produksi.
- Verifier tidak boleh mengisi atau mengubah status keputusan.
