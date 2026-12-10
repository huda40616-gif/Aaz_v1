# P-002 — Design Baseline Freeze

**Versi:** 1.1
**Tanggal:** 2026-12-05
**Status:** `RATIFIED — 2026-12-05`
**Pemilik:** Owner

---

## 1. Tujuan

Membekukan baseline arsitektur hasil Tahap 2 sebagai acuan tunggal untuk
implementasi dan pilot, sehingga perubahan tidak terjadi secara diam-diam.

## 2. Baseline Keputusan (B-01 … B-12)

| ID | Keputusan Baseline | Status | Decision terkait |
|---|---|---|---|
| B-01 | Agentic AI Zero adalah control plane | PROPOSED | — |
| B-02 | OpenCode adalah kandidat coding runtime, **bukan sandbox** | APPROVED | D-01 |
| B-03 | MCP bersifat local-only, read-only, allowlist eksplisit; default nonaktif | APPROVED | D-02 |
| B-04 | FreeLLMAPI adalah kandidat router; pilot default lokal | APPROVED | D-03 |
| B-05 | llama.cpp + Qwen2.5 0.5B adalah kandidat fallback risiko rendah | APPROVED (BERSYARAT) | D-04 |
| B-06 | LangGraph ditunda | DEFERRED | D-05 |
| B-07 | Writer adalah service terpisah dan CREATE-only | APPROVED | D-06 |
| B-08 | Verifier terpisah secara runtime, model, dan konteks | APPROVED | D-07 |
| B-09 | Tablet-only adalah default; Linux server eksternal opsional | APPROVED | D-08 |
| B-10 | OpenClaw di luar cakupan governance | APPROVED | D-09 |
| B-11 | Pilot dibatasi 1 Task ID, 1 Target ID, 1 target, 1 lingkungan | APPROVED | D-10 |
| B-12 | Tidak ada akses instalasi/jaringan/produksi/pribadi/credential tanpa otorisasi terpisah | APPROVED | D-11 |

> **Keputusan Owner 2026-12-05:** D-01…D-12 dicatat di
> `decisions/DECISIONS_RECORD.md`. B-02…B-12 mencerminkan keputusan tersebut;
> B-05 bersyarat dan B-06 ditunda. B-01 tetap `PROPOSED` karena tidak termasuk
> keputusan D-01…D-12. Persetujuan desain tidak menutup gate atau memberi izin
> operasi yang memerlukan otorisasi terpisah.

## 3. Aturan Baseline

- Baseline hanya berubah melalui change request yang disetujui Owner.
- Keputusan yang belum final tercatat di `OPEN_DECISIONS.md` dan **tidak**
  dianggap bagian dari baseline.
- Implementasi yang menyimpang dari baseline harus ditolak atau melalui
  change control.

## 4. Persyaratan (Requirements)

| ID | Persyaratan | Verifikasi |
|---|---|---|
| BASE-01 | Baseline B-01…B-12 terdokumentasi dan berversi | Dokumen + hash |
| BASE-02 | Setiap perubahan baseline memiliki change record | Log perubahan |
| BASE-03 | Implementasi merujuk baseline, bukan asumsi | Traceability |
| BASE-04 | Open Decisions tidak dianggap final | Register status |
| BASE-05 | Baseline tidak mencakup klaim "sandbox" untuk OpenCode | Review dokumen |

## 5. Kriteria Penerimaan P-002

- [ ] Owner meratifikasi B-01…B-12.
- [ ] Open Decisions dipisahkan dari baseline.
- [ ] Change control disetujui.
- [ ] Arsitektur Tahap 2 dirujuk sebagai lampiran resmi.

## 6. Bukti

- Dokumen ini + hash.
- Lampiran arsitektur Tahap 2 (versi final).
- Change record (bila ada).
