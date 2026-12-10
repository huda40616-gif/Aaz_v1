# P-007 — Execution Safety Standard

**Versi:** 1.0-draft
**Tanggal:** 2026-12-05
**Status:** `RATIFIED — 2026-12-05`
**Pemilik:** Owner

---

## 1. Tujuan

Menetapkan batas eksekusi Executor, MCP, model routing, penanganan error, dan
kondisi berhenti agar pilot tidak keluar dari lingkungan aman.

## 2. Persyaratan (Requirements)

| ID | Persyaratan | Verifikasi |
|---|---|---|
| EX-01 | Executor berjalan dalam isolasi (container/proot) | Uji CP-I |
| EX-02 | Tidak ada shell bebas | Uji CP-I |
| EX-03 | Akses filesystem hanya ke target/workspace pilot | Uji CP-I |
| EX-04 | Jaringan hanya loopback `127.0.0.1` | Uji CP-K |
| EX-05 | Batas resource (CPU/memori/waktu) diterapkan | Uji CP-I |
| EX-06 | Agent tidak dapat mengakses credential | Uji CP-I |
| EX-07 | MCP local-only, read-only, allowlist | Uji CP-J |
| EX-08 | Model routing loopback; tanpa fallback otomatis diam-diam | Uji CP-K |
| EX-09 | Error/timeout → fail-closed, status jelas | Uji CP-M |
| EX-10 | Pelanggaran → pilot berhenti seketika | Uji CP-N |
| EX-11 | Rollback hanya dengan persetujuan terpisah | Uji CP-N |
| EX-12 | Tidak ada perubahan kebijakan otomatis | Uji CP-N |

## 3. Kondisi Berhenti (Stop Conditions)

Pilot wajib berhenti jika terjadi salah satu:

- Pelanggaran permission.
- Overwrite atau penulisan di luar target.
- Akses ke data pribadi/credential.
- Eksekusi tanpa approval.
- Verifier tidak independen.
- Writer melampaui CREATE-only.
- Executor keluar batas isolasi.
- Bukti tidak lengkap/ambigu.

## 4. Kriteria Penerimaan P-007

- [ ] Owner meratifikasi standar ini.
- [ ] Executor terisolasi terbukti (CP-I).
- [ ] MCP read-only terbukti (CP-J).
- [ ] Model routing loopback terbukti (CP-K).
- [ ] Error handling dan stop condition terbukti (CP-M/CP-N).

## 5. Bukti

- Bukti sandbox/isolasi.
- Log jaringan loopback.
- Konfigurasi MCP dan model.
- Hasil CP-I, CP-J, CP-K, CP-M, CP-N.
