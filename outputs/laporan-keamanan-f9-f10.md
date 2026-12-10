# Laporan Keamanan F9/F10 — Agentic AI Zero

Tanggal: 2026-12-02
Status keamanan: **PASS_WITH_WARNINGS**
Temuan kritis: **0**
Temuan tinggi: **0**
Temuan sedang: **2**
Temuan rendah: **3**

## 1. Lingkup pemeriksaan

- Batas peran dan jalur eksekusi Multi-Agent.
- Approval dan kemungkinan bypass.
- Policy Engine dan validasi argumen tool.
- Akses filesystem, path traversal, symlink, dan root penelitian.
- Kontrak pesan dan injeksi prompt.
- Redaksi audit, batas ukuran, dan rotasi log.
- Isolasi/retensi memory dan persistent memory.
- Provider lokal vs eksternal dan fallback jaringan.
- Proses/daemon yang tertinggal.

## 2. Bukti pemeriksaan

Perintah pencarian kode:

    grep -rnE "subprocess|os\.system|popen|shell=True|eval\(|exec\(" \
      --include='*.py' agents runtime providers memory security tools

Hasil: tidak ada pemanggilan shell/subprocess/eval/exec pada modul runtime
yang diaudit.

Pencarian endpoint:

    grep -rnE "https?://" --include='*.py' agents runtime providers \
      memory security tools

Hasil: hanya literal loopback `127.0.0.1` pada `runtime/config.py`.

Pencarian jalur eksekusi registry:

    grep -rn "registry.call\\|\\.call(" --include='*.py' agents runtime security

Hasil: satu pemanggilan `registry.call()` di
`runtime/agent_runtime.py:378`; tidak ada pemanggilan langsung dari peran.

Pemeriksaan approval:

    grep -rn "ApprovalManager\\|approvals\\." --include='*.py' agents

Hasil: hanya `AgentLoop` (jalur single-agent) dan `Executor.reject()`.
Executor tidak memiliki kemampuan menyetujui.

Pemeriksaan impor: 27 modul berhasil diimpor tanpa import cycle.

## 3. Kontrol yang terverifikasi

- Executor selalu melalui `AgentRuntime.prepare()` dan
  `AgentRuntime.execute()`; Policy Engine dievaluasi dua kali.
- Tindakan `write_file`, `edit_file`, dan `create_directory` memerlukan
  approval; penolakan tidak mengeksekusi tool.
- Approval duplikat ditolak oleh Runtime (`_consumed`) dan Orchestrator.
- Pratinjau approval gagal menutup (fail-closed); argumen tidak dikenal,
  tipe salah, atau terlalu panjang menolak tindakan.
- Verifier tidak menerima Runtime, Registry, atau ApprovalManager.
- Researcher memakai `resolve_within()` dan tidak dapat menulis.
- Kontrak pesan menolak field asing/duplikat, output > 16 KiB, pesan
  > 64 KiB, dan pola kredensial.
- Goal dengan pola kredensial ditolak sebelum provider dipanggil.
- Planner menolak pola kredensial pada deskripsi dan arguments.
- Memory menolak key/nilai sensitif dan memvalidasi ulang data persistent.
- Audit meredaksi key sensitif/pola kredensial, membatasi entri 8 KiB, dan
  memutar log pada 2 MiB.
- Default provider adalah lokal; FreeLLMAPI hanya jika dipilih eksplisit.
- Tidak ada fallback otomatis saat provider gagal.
- Tidak ada proses server/daemon yang tertinggal setelah pengujian.

## 4. Temuan terbuka

### F9-SEC-01 — Timeout tidak menghentikan tool yang sudah berjalan

- Severity: **Medium**
- Lokasi: `agents/orchestrator.py:121` dan `:139`
- Bukti: `_run_with_timeout()` menjalankan callable pada thread daemon dan
  berhenti menunggu saat timeout. Thread Python tidak dapat dihentikan paksa.
- Risiko: Status task dapat menjadi `timeout`/`failed` sementara tool yang
  sudah mulai berjalan masih menyelesaikan efek samping. Ini dapat
  menimbulkan ketidaksesuaian antara status dan efek aktual.
- Remediasi: tambahkan timeout di level tool/IO, batalkan operasi yang
  mendukung cancellation, atau jangan gunakan timeout thread untuk operasi
  tulis; gunakan deadline yang diperiksa sebelum efek samping.
- Verifikasi: uji tool yang sengaja tidur/terblokir dan pastikan tidak ada
  efek samping setelah status timeout (belum dapat diuji penuh di thread
  Python).

### F9-SEC-02 — Executor tidak dikurung ke workspace

- Severity: **Medium**
- Lokasi: `security/path_guard.py:10-37`
- Bukti: `validate_workspace_path()` secara eksplisit "tidak lagi membatasi
  akses ke workspace"; path absolut dan relatif diperbolehkan. Hanya
  Researcher yang memakai `resolve_within()`.
- Risiko: Setelah approval, tool filesystem dapat membaca/menulis path di
  luar workspace sesuai izin OS/Termux. Approval adalah satu-satunya
  penghalang untuk path di luar workspace.
- Remediasi: tambahkan root workspace/allowlist pada Policy Engine atau
  gunakan `resolve_within()` untuk tool Executor, dengan pengecualian
  eksplisit yang memerlukan approval tambahan.
- Verifikasi: uji `read_file`/`write_file` dengan path absolut di luar
  workspace dan pastikan ditolak sebelum tool dipanggil.

### F9-SEC-03 — Rotasi audit dapat menghapus bukti lama

- Severity: **Low**
- Lokasi: `security/audit.py:112`
- Bukti: log aktif diputar ke `<nama>.1`; berkas `.1` sebelumnya ditimpa.
  Fallback jika rotasi gagal mengosongkan log aktif.
- Risiko: Pada task sangat panjang atau log > 2 MiB, bukti lama hilang.
  Verifier akan melaporkan `INCONCLUSIVE`, bukan PASS, sehingga tidak ada
  klaim sukses palsu; namun audit forensik terbatas.
- Remediasi: arsipkan dengan checksum, naikkan batas secara terukur, atau
  kirim event penting ke penyimpanan terpisah.
- Verifikasi: uji rotasi berulang dan pastikan event penting tetap dapat
  direkonstruksi atau status verifikasi menjadi INCONCLUSIVE.

### F9-SEC-04 — Status task/approval hanya di memori

- Severity: **Low**
- Lokasi: `runtime/task_manager.py:82`
- Bukti: `TaskManager` menyimpan task dan antrean di dictionary/deque
  proses. Restart menghapus status dan approval pending.
- Risiko: Pengguna dapat kehilangan konteks task; approval lama tidak dapat
  dilanjutkan. Tidak ada eksekusi otomatis setelah restart, sehingga risiko
  keamanan langsung rendah.
- Remediasi: persist status task/approval dengan skema tervalidasi, atau
  dokumentasikan bahwa sesi tidak dapat dilanjutkan setelah restart.
- Verifikasi: restart proses dan pastikan tidak ada task yang dieksekusi
  otomatis.

### F9-SEC-05 — Deteksi sensitif Researcher berbasis pola

- Severity: **Low**
- Lokasi: `agents/researcher.py:18-78`
- Bukti: penolakan memakai nama file sensitif dan pola kredensial; ekscerpt
  hingga 600 karakter dapat memuat data pribadi yang tidak cocok pola.
- Risiko: Data non-kredensial yang sensitif dapat masuk ke ringkasan/konteks.
- Remediasi: allowlist ekstensi/root yang lebih ketat, klasifikasi data,
  atau persetujuan tambahan untuk sumber non-dokumentasi.
- Verifikasi: uji sumber sintetis berisi data pribadi dan pastikan
  kebijakan yang dipilih menolak atau menandainya.

## 5. Temuan F8 yang dibawa

F8 tetap **PASS_WITH_VERIFICATION_LIMITATION**. Pembacaan tabel listener
kernel menghadapi PermissionError; verifikasi independen bind loopback
belum sepenuhnya terbukti. Tidak ada perubahan status pada laporan ini.

## 6. Kesimpulan

Tidak ditemukan Critical atau High. Dua temuan Medium berkaitan dengan
batas efek samping timeout dan pengurungan path Executor. Keduanya layak
ditangani sebelum penggunaan produksi yang lebih luas. Untuk penggunaan
lokal dengan approval manual, risiko dapat diterima dengan catatan.
