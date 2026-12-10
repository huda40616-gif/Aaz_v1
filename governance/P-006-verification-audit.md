# P-006 — Verification & Audit Integrity Standard

**Versi:** 1.0-draft
**Tanggal:** 2026-12-05
**Status:** `RATIFIED — 2026-12-05`
**Pemilik:** Owner

---

## 1. Tujuan

Menjamin Verifier benar-benar independen dan audit bersifat append-only,
tahan manipulasi, serta memiliki correlation ID lengkap dan redaksi teruji.

## 2. Persyaratan (Requirements)

| ID | Persyaratan | Verifikasi |
|---|---|---|
| VA-01 | Verifier berjalan di runtime/proses terpisah | Uji CP-H |
| VA-02 | Verifier memakai model/konteks terpisah | Uji CP-H |
| VA-03 | Verifier read-only; tanpa tool tulis/shell | Uji CP-H |
| VA-04 | Verifier hanya melaporkan `PASS/FAIL/INCONCLUSIVE/NOT_RUN` | Uji CP-H |
| VA-05 | Verifier tidak menutup gate dan tidak melakukan remediasi | Uji CP-H |
| VA-06 | Audit bersifat append-only | Uji CP-L |
| VA-07 | Audit memakai hash chain (`prev_hash` + `entry_hash`) | Uji CP-L |
| VA-08 | Setiap entri memuat `task_id`, `target_id`, `approval_id`, `evidence_id`, `gate_id`, `agent_id` | Uji CP-L |
| VA-09 | Redaksi secret teruji (pola + key sensitif) | Uji CP-L |
| VA-10 | Deteksi manipulasi/penghapusan entri | Uji CP-L |
| VA-11 | Retensi dan integritas bukti terjaga | Review + uji |

## 3. Aturan Verifikasi

- Verifier menerima bukti yang sudah tercatat; tidak menjalankan aksi.
- Status selain empat nilai resmi dianggap pelanggaran.
- Ambiguitas → `INCONCLUSIVE`; bukan `PASS`.
- Hanya Owner yang menafsirkan hasil untuk penutupan gate.

## 4. Kriteria Penerimaan P-006

- [ ] Owner meratifikasi standar ini.
- [ ] Verifier terpisah runtime/model/konteks terbukti (CP-H).
- [ ] Audit append-only + hash chain valid (CP-L).
- [ ] Correlation ID lengkap dan redaksi lulus.
- [ ] Tidak ada remediasi/penutupan gate oleh Verifier.

## 5. Bukti

- Konfigurasi/pemisahan runtime Verifier.
- Root hash dan verifikasi rantai.
- Sampel audit dengan ID lengkap.
- Hasil uji redaksi dan manipulasi.
