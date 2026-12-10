# Governance Baseline — Agentic AI Zero

**Versi:** 1.1
**Tanggal:** 2026-12-05
**Status:** `RATIFIED (P-001–P-007, G0–G7); D-01–D-12 DECIDED (D-05 DEFERRED)`
**Pemilik kewenangan:** Owner
**Lokasi kerja:** working copy terpisah (`~/agentic-ai-zero-pilot-work`)
**Repositori audit asli:** `~/agentic-ai-zero` (tidak diubah)

---

## 1. Tujuan

Direktori ini memuat artefak governance minimum (P-001–P-007, G0–G7, dan register
Open Decisions) yang menjadi prasyarat Stage A / Controlled Pilot.

Artefak ini **bukan bukti implementasi**. Pembuatan dokumen tidak menutup gate,
tidak mengubah status `NOT_READY`, dan tidak memberi otorisasi eksekusi.

## 2. Aturan Otomatis yang Tetap Berlaku

1. Hanya **Owner** yang berwenang menutup gate.
2. **Verifier** hanya melaporkan `PASS`, `FAIL`, `INCONCLUSIVE`, atau `NOT_RUN`.
3. **Verifier tidak boleh** menutup gate atau melakukan remediasi.
4. Desain/dokumen **bukan** bukti implementasi.
5. Jika bukti tidak cukup atau ambigu → berhenti (`INCONCLUSIVE`/`NOT_READY`).
6. Kegagalan apa pun → hentikan pilot; rollback butuh persetujuan terpisah.
7. Tidak ada akses produksi, data pribadi, credential, remote MCP, atau shell bebas
   dalam cakupan pilot.
8. Instalasi, akses jaringan/API eksternal, aktivasi MCP, dan eksekusi uji tetap
   memerlukan otorisasi terpisah, kecuali Owner menyatakan lain secara tertulis.

## 3. Struktur

```
governance/
  README.md                     # indeks & aturan (dokumen ini)
  P-001-governance-mandate.md   # mandat & kewenangan
  P-002-design-baseline.md      # baseline desain (PROPOSED)
  P-003-environment-isolation.md
  P-004-role-permission-model.md
  P-005-write-integrity.md
  P-006-verification-audit.md
  P-007-execution-safety.md
  GATES.md                      # definisi G0–G7 + acceptance criteria
  OPEN_DECISIONS.md             # register keputusan Owner
  TASK_REGISTER.md              # register task Phase 0–11
  PHASE0_BASELINE_AUDIT.md      # laporan audit baseline
  STATUS.md                     # matriks kesiapan (tetap NOT_READY)
  MANIFEST.sha256               # hash integritas artefak
decisions/
  OPEN_DECISIONS_STATUS.md      # grouping & rekomendasi keputusan
  DECISIONS_RECORD.md          # catatan keputusan Owner D-01…D-12
  OWNER_CHOICES_2026-12-06.md  # pilihan target A-04 dan anchor CP-L
  RATIFICATION_PACKET.md        # paket tanda tangan Owner
  RATIFICATION_RECORD.md        # catatan ratifikasi Owner P-001…P-007/G0…G7
  AUDIT_ANCHOR_INTAKE.md        # intake anchor audit offline CP-L
  A05_LINUX_HOST_AUTH_REQUEST.md # permintaan otorisasi host/container
reports/
  phase-0-baseline-audit.md
  phase-1-governance-ratification.md
  phase-3-security-controls.md
  phase-3-write-surface-review.md
  phase-3-cp-evidence.md
  phase-3-cp-l-remediation-design.md
  phase-3-cp-h-remediation-design.md
  next-remediation-execution-2026-12-06.md
  phase-4-runtime-recovery.md
  phase-5-a04-isolation-design.md
evidence/
  audit-anchors/README.md      # intake anchor offline CP-L (tanpa private key)
```

## 4. Legenda Status

| Status | Arti |
|---|---|
| `DRAFT` | Artefak dibuat, menunggu ratifikasi Owner |
| `RATIFIED` | Disetujui Owner; menjadi baseline |
| `SUPERSEDED` | Digantikan versi/artefak lain |
| `PASS` / `FAIL` / `INCONCLUSIVE` / `NOT_RUN` | Status laporan Verifier |
| `NOT_READY` / `READY` | Status kesiapan keseluruhan (hanya Owner yang menetapkan `READY`) |

## 5. Versioning & Integritas

- Setiap dokumen memuat ID, versi, tanggal, status, dan pemilik.
- Perubahan harus melalui change record (lihat P-001 §Change Control).
- `MANIFEST.sha256` memuat hash SHA-256 setiap artefak. Manifest harus
  diperbarui setiap kali artefak berubah.
- Verifikasi integritas: `sha256sum -c governance/MANIFEST.sha256`.

## 6. Hubungan dengan Repositori Audit

Artefak ini disusun untuk kemudian diadopsi ke repositori utama **setelah**
Owner meratifikasi. Repositori audit `~/agentic-ai-zero` tidak diubah selama
penyusunan draft ini.
