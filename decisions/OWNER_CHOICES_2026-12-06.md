# Owner Choices — A-04 Target and CP-L Anchor

**Tanggal:** 2026-12-06
**Sumber:** jawaban Owner dalam sesi OpenCode
**Status:** `CHOICES RECORDED; IMPLEMENTATION/OPERATIONS AUTHORIZATION PENDING`

## 1. Keputusan Desain

1. **CP-L audit anchor:** Owner memilih anchor offline yang akan ditandatangani
   Owner. Payload dapat disiapkan di working copy; private key tetap di Owner.
2. **A-04 target:** Owner memilih Linux container host sebagai target desain.

## 2. Batas Keputusan

Pilihan desain ini **tidak** mengizinkan:

- membaca/menyalin private key atau audit log aplikasi;
- memperoleh host, memasang paket, mengubah sistem, atau membuka jaringan;
- aktivasi service/MCP, pilot, rollback, atau akses produksi;
- menjalankan CP-I/TC terkait tanpa test authorization dan containment yang
  dibuktikan;
- penutupan gate.

## 3. Langkah Lanjutan yang Masih Dibutuhkan

- Owner menandatangani payload anchor offline dan menaruh payload/signature
  serta keputusan trust pada media/lokasi independen yang disetujui.
- A-05 tetap `PENDING`: tentukan host yang tersedia, package/install scope,
  network policy, fixture root, dan stop condition sebelum setup.
- A-04 tetap `PENDING/BLOCKED` sampai environment tersedia dan CP-I membuktikan
  containment.
- G1/G4/G5 tetap `OPEN`; proyek tetap `NOT_READY`.

## 4. Artefak Terkait

- `decisions/AUDIT_ANCHOR_INTAKE.md`
- `reports/phase-3-cp-evidence.md`
- `reports/phase-5-a04-isolation-design.md`
- `governance/TASK_REGISTER.md`
