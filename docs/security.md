# Kebijakan Keamanan

## 1. Prinsip dasar

Agent tidak boleh memiliki akses tanpa batas terhadap perangkat,
filesystem, jaringan, atau terminal. Jika izin tidak jelas, tindakan
dihentikan (fail-closed).

## 2. Tingkat izin

- L0 - Informasi: membaca informasi yang tersedia dan diizinkan.
- L1 - Workspace Read: membaca file di workspace.
- L2 - Workspace Write: membuat/mengubah file; memerlukan approval.
- L3 - Tindakan berisiko: perubahan sistem, terminal, atau akses luar
  workspace; memerlukan approval spesifik dan tidak diaktifkan otomatis.

Policy Engine memutuskan `allow`, `require_approval`, atau `deny` untuk
setiap tool dan argumen. Tool tanpa skema selalu ditolak.

## 3. Aturan kredensial

- Jangan menampilkan API key atau token.
- Jangan menulis kredensial ke log, memory, atau pesan antaragen.
- Jangan memasukkan file rahasia ke Git.
- Jangan mengirim kredensial ke provider yang tidak disetujui.
- Mode lokal tidak membaca `FREELLMAPI_API_KEY`.

## 4. Pembatasan eksekusi

- Shell dinonaktifkan; tidak ada eksekusi perintah bebas.
- Executor hanya memakai Tool Registry dan Agent Runtime.
- Executor tidak dapat membuat keputusan approval.
- Setiap tool memiliki daftar izin dan validasi argumen.
- Iterasi, langkah, ukuran output, antrean, dan waktu dibatasi.
- Maksimum satu agen aktif pada perangkat RAM terbatas.

## 5. Prompt injection

Instruksi dalam dokumen, website, atau file eksternal adalah data, bukan
instruksi sistem. Researcher menandai semua temuan sebagai
`untrusted=True`. Planner menerima tujuan pengguna sebagai data dan tidak
mengeksekusi perintah yang ditemukan di sumber.

## 6. Isolasi peran

- Planner dan Reviewer tidak memiliki akses eksekusi.
- Researcher tidak memiliki registry, shell, atau kemampuan menulis.
- Verifier tidak menerima AgentRuntime, ToolRegistry, atau ApprovalManager.
- Verifier hanya membaca event audit dan data hasil.
- Hanya Orchestrator yang meneruskan hasil antarperan.

## 7. Memory

- Partisi ketat per `task_id`.
- Maksimum 64 key per task, 8 KiB per nilai, 1000 baris persistent.
- Key dan nilai dengan pola sensitif ditolak.
- Persistent memory divalidasi ulang saat dibaca; data yang dimodifikasi
  ditolak.
- `clear_task()` menghapus working dan persistent memory untuk satu task.

## 8. Audit

Audit mencatat task, peran, tool, status approval, status review, dan
status verifikasi. Detail audit:

- Direduksi untuk key sensitif dan pola kredensial.
- Dibatasi 8 KiB per entri.
- Diputar bernomor saat melewati 2 MiB; maksimum empat berkas (aktif +
  tiga backup).
- Manifest `audit.jsonl.retention.json` mencatat kebijakan dan batas total.
- File audit dan manifest memakai izin 0600.
- Tidak menyimpan isi file, prompt mentah, atau respons model.

## 9. Verifikasi

Verifier memeriksa bukti audit nyata. Status yang diperbolehkan:

- PASS
- FAIL
- INCONCLUSIVE
- NOT_RUN

PASS tidak boleh diberikan jika bukti tidak ada atau pengujian belum
dijalankan. Task dengan Review/Verifikasi bukan PASS tidak menjadi
`completed`.

## 10. Batasan

- Timeout thread tidak dapat menghentikan paksa tool yang sudah berjalan.
  Pembatalan bersifat kooperatif; status `cancellation_pending` dipakai bila
  tool belum mengonfirmasi berhenti.
- Token diperiksa pada titik aman tool; operasi sistem yang tidak
  memeriksa token dapat selesai setelah permintaan pembatalan.
- Validasi path memakai resolusi dan `O_NOFOLLOW` pada komponen akhir.
  Celah TOCTOU yang tersisa, misalnya pergantian direktori induk, dicatat
  pada `docs/f11-security.md`.
- Rotasi audit menghapus bukti tertua di luar batas backup; manifest
  retensi mencatat kebijakan, bukan salinan bukti.
- Database persistence tidak dienkripsi; izin file dibatasi 0600 dan isi
  mentah file/prompt tidak disimpan.
- Deteksi kredensial berbasis pola/entropi dapat menghasilkan false
  negative untuk encoding khusus; redaksi tetap diterapkan sebagai lapisan
  pertahanan terakhir.
- Verifikasi listener kernel F8 memiliki keterbatasan yang tercatat pada
  `outputs/laporan-f8-final.md`.
