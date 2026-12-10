# Phase 5 — A-04 Executor Isolation Design Readiness

**Tanggal:** 2026-12-05
**Task:** `T-107`, `T-401` (design/readiness only)
**Target:** `TGT-EXEC-ISO`, `TGT-ENV-ISO`
**Status:** `DESIGN REVIEW — IMPLEMENTATION/CP-I NOT RUN`
**Project status:** `NOT_READY`; G1/G4 remain `OPEN`.

---

## 1. Tujuan

Menetapkan batas keputusan dan bukti yang dibutuhkan untuk membuktikan
Executor/Verifier containment sesuai P-003 dan P-007, tanpa melakukan
instalasi, konfigurasi sistem, service activation, atau akses jaringan.

## 2. Otorisasi dan Scope

- Owner meminta proyek dilanjutkan mengikuti rekomendasi sebelumnya.
- Review ini dibatasi pada desain dan artefak governance di working copy.
- Tidak ada inspeksi sistem di luar artefak proyek, test, instalasi, network,
  service, MCP, pilot, rollback, atau produksi.

## 3. Sumber Governance

- P-003 §§2–5: ISO-01…ISO-12 dan bukti environment.
- P-007 §§2–5: EX-01…EX-12 dan stop conditions.
- GATES.md G1/G4: bukti sandbox, access logs, network/resource limits.
- Authorization Queue A-04: isolasi Executor + lingkungan uji masih `PENDING`.

## 4. Baseline Aplikasi yang Teramati

Desain saat ini menjalankan `AgentRuntime`, Executor, dan `ProcessWriter` pada
UID aplikasi yang sama. Writer dan Verifier memakai subprocess, tetapi
subprocess tersebut bukan OS security boundary.

## 5. Kriteria Teknis yang Belum Terbukti

- ISO-02: `HOME`, `XDG_CONFIG_HOME`, `TMPDIR`, `OPENCODE_CONFIG` terisolasi.
- ISO-03/04: tidak ada akses repo utama, FreeLLMAPI, atau konfigurasi global.
- ISO-07: egress hanya loopback.
- ISO-10: source read-only dalam runtime uji.
- ISO-11: isolasi proses yang dapat dibuktikan.
- EX-01/03/05/06: Executor terbatas pada workspace, resource, dan credential.

## 6. Arti “Proses Terpisah”

Subprocess membantu memisahkan memory/context dan API, tetapi tidak membatasi
filesystem, network, UID, atau kemampuan proses anak bila terjadi bug.
ProcessWriter dan ProcessVerifier saat ini **tidak boleh disebut sandbox**.

## 7. Candidate A — Android Isolated Process/Service

Membutuhkan host/application boundary yang menyediakan UID/permission berbeda,
filesystem allowlist, deny-by-default network, resource limits, dan IPC schema
yang dibatasi. Kelayakan di Termux belum dibuktikan; kemungkinan memerlukan
native Android packaging/integration dan pemasangan.

## 8. Candidate B — Isolated Linux Host

Host terpisah dapat menyediakan container/namespaces, read-only bind mounts,
seccomp/capabilities, resource limits, dan firewall. Ini membutuhkan pemilihan
host serta otorisasi instalasi/jaringan/server terpisah (A-05), sehingga tidak
termasuk scope sekarang.

## 9. Candidate C — proot/CLI Sandbox

Jangan menganggap virtualisasi path/user-space sebagai batas keamanan OS
tanpa bukti enforcement terhadap escape, network, process, dan resource.
OpenCode, Termux, subprocess biasa, dan proot saja tidak membuktikan EX-01.

## 10. Candidate yang Ditolak

- Mengklaim proses Python terpisah sebagai sandbox.
- Mengandalkan prompt/policy aplikasi sebagai pengganti OS enforcement.
- Mengaktifkan jaringan/provider/MCP untuk menguji isolasi.
- Menggunakan data/credential nyata atau melakukan bypass pada permission denial.

## 11. Threat Boundary

Kontrol yang dibutuhkan harus menahan Executor yang compromised, bukan hanya
perilaku model yang patuh. Dengan UID sama, proses dapat mengakses file yang
sama dengan parent; karena itu batas saat ini tidak memenuhi containment
independen.

## 12. Evidence Plan (setelah environment disetujui)

1. Snapshot process/UID/mount/capabilities dan environment variables terisolasi.
2. Bukti read-only source mount dan allowlist workspace.
3. Uji traversal/symlink dan upaya akses file di luar workspace.
4. Uji egress deny dengan hanya loopback allow.
5. Uji resource/time limits dan stop condition.
6. Synthetic-only evidence; audit disimpan terpisah dari log proyek utama.

## 13. Test Plan

CP-I-01…03 dan CP-K-01 hanya setelah test root, network policy, dan containment
disetujui. Tidak ada test dijalankan pada review ini. Jika konfigurasi terisolasi
atau containment tidak dapat dibuktikan, hasil wajib `INCONCLUSIVE` dan berhenti.

## 14. Authorization yang Dibutuhkan

- **A-04:** pilih target containment (Android isolated service atau host terpisah),
  batas filesystem/network/resource, fixture root, dan test IDs.
- **A-05:** instalasi/perubahan sistem/jaringan/server hanya melalui keputusan
  terpisah; tidak tercakup A-04.
- **A-06/A-07/A-08:** MCP, pilot, rollback tetap terpisah.

## 15. Status Gate dan Blocker

- G1: `OPEN — NOT_READY` (ISO-01…ISO-12 belum dibuktikan).
- G4: `OPEN — NOT_READY` (CP-I belum dijalankan; no sandbox evidence).
- T-107/T-401: tetap belum diterima; no environment/containment evidence.
- Tidak ada gate yang ditutup.

## 16. Rekomendasi

**Jangan lanjutkan Executor ke pilot.** Minta Owner memilih salah satu target
containment pada §7 atau §8 dan memberikan otorisasi A-04 yang spesifik. Bila
pilihan yang tersedia tidak dapat membuktikan OS enforcement tanpa instalasi
atau server eksternal, pertahankan `NOT_READY` dan catat blocker—jangan
menurunkan standar keamanan secara diam-diam.

---

## Addendum — Owner Target Selection (2026-12-06)

Owner memilih **Linux container host** sebagai target desain A-04.
Pemilihan desain ini bukan otorisasi A-05 untuk memperoleh/mengonfigurasi host,
memasang paket, atau membuka jaringan. Semua pekerjaan runtime/CP-I tetap
`BLOCKED` sampai host, fixture root, batas network/filesystem/resource, dan
otorisasi A-05 ditentukan secara eksplisit.

## Candidate Linux Container Profile (Design-Only)

Ini baseline usulan untuk host Linux yang Owner pilih; belum dijalankan dan
bukan bukti CP-I:

- Rootless Podman/container; tidak memakai host PID/network/IPC namespace.
- Network `none` untuk Executor; model lokal, bila kelak diuji, harus berada di
  namespace yang sama atau memakai proxy loopback yang disetujui.
- Root filesystem dan source image read-only; satu workspace target saja
  writable.
- Drop seluruh Linux capabilities, `no-new-privileges`, default seccomp,
  tanpa device mounts, privileged mode, host socket, atau host path tambahan.
- Batas CPU, memory, process count, file size, dan wall-clock timeout eksplisit.
- Environment container allowlist; tidak mewariskan `HOME`, XDG global,
  API keys, token, maupun OpenCode configuration.
- Audit disimpan/ditandatangani di luar container oleh parent yang dipercaya;
  container tidak diberi akses tulis ke audit chain atau signing key.
- Image provenance, package list, host identifier, fixture root, dan cleanup
  wajib dicatat sebelum A-05.

### Uji penerimaan setelah A-05/A-04

1. Verifikasi uid/mount/capabilities dan environment di dalam container.
2. Buktikan source mount read-only dan hanya workspace target writable.
3. Uji symlink/traversal, akses file host, device, host socket, dan shell.
4. Buktikan network egress ditolak dan loopback model hanya berjalan jika
   berada dalam namespace yang sama.
5. Ukur resource/time limits dengan input sintetis; pastikan timeout
   menghasilkan status fail-closed.
6. Simpan stdout/stderr tersaring, audit terpisah, hash image/config, dan
   cleanup proof. CP-I/TC tidak boleh diberi `PASS` tanpa bukti tersebut.
