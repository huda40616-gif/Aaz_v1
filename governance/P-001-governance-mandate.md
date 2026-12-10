# P-001 — Governance Mandate & Authority

**Versi:** 1.0-draft
**Tanggal:** 2026-12-05
**Status:** `RATIFIED — 2026-12-05`
**Pemilik:** Owner

---

## 1. Tujuan

Menetapkan kewenangan, ruang lingkup, prinsip, dan larangan yang mengikat
seluruh pekerjaan Agentic AI Zero, termasuk Stage A dan Controlled Pilot.

## 2. Ruang Lingkup

- **Termasuk:** Agentic AI Zero (control plane, agent, Writer, Verifier,
  Executor, audit, model routing, MCP lokal).
- **Tidak termasuk:** OpenClaw dan seluruh data/konfigurasinya.

## 3. Kewenangan

| Kewenangan | Pemegang |
|---|---|
| Menetapkan/mengubah kebijakan | Owner |
| Menutup/membuka gate | Owner (satu-satunya) |
| Menyetujui implementasi | Owner |
| Menyetujui instalasi & akses jaringan | Owner (terpisah) |
| Menyetujui rollback | Owner (terpisah) |
| Melaporkan status verifikasi | Verifier (`PASS/FAIL/INCONCLUSIVE/NOT_RUN`) |
| Melaksanakan pekerjaan | Agen sesuai permission matrix (P-004) |

## 4. Persyaratan (Requirements)

| ID | Persyaratan | Verifikasi |
|---|---|---|
| GOV-01 | Owner adalah satu-satunya pihak yang menutup gate | Audit keputusan + GATES.md |
| GOV-02 | Ruang lingkup Stage A dibatasi pada Agentic AI Zero; OpenClaw dikecualikan | Dokumen lingkup |
| GOV-03 | Tidak ada implementasi, instalasi, pengujian, atau akses produksi tanpa otorisasi tertulis | Log otorisasi |
| GOV-04 | Keputusan berbasis bukti aktual; dokumen desain bukan bukti implementasi | Traceability matrix |
| GOV-05 | Fail-closed: bila bukti kurang/ambigu, berhenti | Catatan insiden |
| GOV-06 | Verifier tidak melakukan remediasi dan tidak menutup gate | Laporan Verifier |
| GOV-07 | Least privilege dan separation of duties | P-004 + uji CP-C |
| GOV-08 | Seluruh keputusan dan aktivitas dapat diaudit | P-006 + uji CP-L |
| GOV-09 | Pilot tidak menyentuh produksi, data pribadi, atau credential | P-003 + uji CP-I |
| GOV-10 | Setiap perubahan baseline melalui change control | Change record |

## 5. Larangan

- Gate ditutup tanpa keputusan Owner.
- Auto-remediasi oleh Verifier.
- Auto-rollback tanpa persetujuan terpisah.
- Perubahan kebijakan otomatis oleh agent.
- Akses shell bebas, remote MCP, atau jaringan eksternal dalam pilot.
- Penggunaan credential oleh agent.

## 6. Change Control

1. Usulan perubahan diajukan dengan ID, alasan, dan dampak.
2. Verifier menilai dampak (tanpa menyetujui).
3. Owner memutuskan `APPROVE`/`REJECT`.
4. Versi dokumen dinaikkan; `MANIFEST.sha256` diperbarui.

## 7. Kriteria Penerimaan P-001

- [ ] Owner meratifikasi dokumen ini.
- [ ] Daftar kewenangan dan larangan disetujui.
- [ ] Change control disetujui.
- [ ] Bukti ratifikasi tercatat (tanggal + identitas Owner).

## 8. Bukti

- Dokumen ini (versi + hash).
- Catatan ratifikasi Owner.
- Referensi ke GATES.md dan P-004.
