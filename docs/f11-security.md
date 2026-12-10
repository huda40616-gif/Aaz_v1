# F11 — Keamanan

Dokumen ini merangkum model ancaman, kontrol, dan risiko sisa F11. Isinya
tidak menggantikan audit independen; temuan lengkap ada di
`outputs/laporan-f11-final-security-audit.md`.

## 1. Aset yang dilindungi

- File pengguna di luar workspace proyek.
- Kredensial, token, private key, dan file konfigurasi sensitif.
- Integritas file workspace.
- Konsistensi task, approval, dan audit setelah crash/restart.
- Model lokal dan endpoint inference loopback.
- Metadata operasional yang disimpan di SQLite/audit.

## 2. Model ancaman utama

| ID | Ancaman | Dampak |
|---|---|---|
| T1 | Path traversal / absolute path keluar workspace | baca/tulis file di luar izin |
| T2 | Symlink escape / TOCTOU | akses atau penimpaan file di luar workspace |
| T3 | Tool berjalan terus setelah timeout | klaim palsu bahwa task berhenti |
| T4 | Approval dipakai ulang atau berlaku setelah restart | eksekusi tanpa izin baru |
| T5 | Task crash saat running dianggap sukses | status palsu dan replay |
| T6 | Researcher membaca kredensial atau file sensitif | kebocoran data |
| T7 | Prompt injection di sumber penelitian | eksekusi instruksi asing |
| T8 | Audit membocorkan atau kehilangan bukti | kebocoran / hilangnya forensik |
| T9 | Endpoint inference terbuka ke non-loopback | eksposur jaringan |
| T10 | Database/audit terbaca pengguna lain | kebocoran metadata |

## 3. Kontrol yang diterapkan

### 3.1 Isolasi path (T1, T2)

- Satu `WorkspaceGuard` untuk semua operasi filesystem.
- Resolusi path dan containment dengan `commonpath`.
- Penolakan path kosong, NUL, terlalu panjang, dan root sebagai file.
- `O_NOFOLLOW` pada komponen akhir.
- Verifikasi descriptor via `/proc/self/fd`.
- `write_file` memakai `O_CREAT|O_EXCL` sehingga tidak menimpa.
- `edit_file` memverifikasi isi file sebelum `os.replace` dan menyimpan
  backup di dalam workspace.
- Symlink yang menunjuk keluar workspace ditolak untuk baca, tulis, edit,
  create, dan list.

### 3.2 Timeout dan pembatalan (T3)

- `CancellationToken` menyimpan status permintaan dan pengakuan.
- Deadline diperiksa pada titik aman tool.
- Tool non-kooperatif dilaporkan `cancellation_pending`, bukan `cancelled`.
- Audit mencatat `tool_execution_cancelled`,
  `tool_execution_cancellation_pending`, dan `tool_execution_timeout`
  secara terpisah.
- Tidak ada klaim bahwa thread sudah dihentikan paksa.

### 3.3 Approval (T4)

- Approval memiliki TTL (default 1 jam).
- Approval `approved` yang belum dipakai sebelum restart menjadi `expired`.
- Approval `consumed` tidak dapat dipakai ulang.
- `consume()` memakai lock proses dan menandai waktu konsumsi.
- Argumen diverifikasi terhadap fingerprint approval; perubahan argumen
  ditolak sebelum tool dijalankan.

### 3.4 Persistensi dan recovery (T5)

- Task `running` setelah restart menjadi `interrupted`.
- Task `planning`/`waiting_approval` menjadi `recovery_required`.
- Tidak ada eksekusi otomatis saat recovery.
- Task `pending` boleh masuk antrean kembali, tetapi tidak dijalankan tanpa
  permintaan pengguna.
- Database memakai transaksi eksplisit dan izin `0600`.

### 3.5 Researcher (T6, T7)

- Read-only, tanpa shell/registry.
- Allowlist sumber dan root.
- Denylist nama, suffix, dan direktori sensitif.
- Batas jumlah sumber, ukuran sumber, dan total excerpt.
- Deteksi kredensial dan entropi tinggi sebelum kutipan dibuat.
- Redaksi excerpt sebagai lapisan terakhir.
- Semua temuan `untrusted=True`; konten tidak pernah dieksekusi.

### 3.6 Audit (T8, T10)

- Redaksi key dan pola kredensial.
- Batas 8 KiB per detail; event tunggal yang melebihi batas rotasi
  dipotong.
- Rotasi bernomor dan manifest retensi.
- Izin file `0600`.
- Baris audit rusak tidak menghentikan pembacaan; ditandai
  `audit_line_invalid`.

### 3.7 Inference lokal (T9)

- `LocalLLMProvider` hanya menerima URL HTTP numerik loopback.
- Hostname seperti `localhost` ditolak untuk menghindari DNS rebinding.
- Userinfo, query, fragment, path tak dikenal, HTTPS, dan port tidak valid
  ditolak.
- Benchmark hanya mengikat `127.0.0.1:8080`.
- Server dihentikan dan port diverifikasi menolak koneksi setelah uji.

### 3.8 Kredensial dan data sensitif

- Tidak membaca `freellmapi-secret-plan.json`, `.env`, atau file kredensial.
- Mode lokal tidak membaca `FREELLMAPI_API_KEY`.
- Laporan dan audit tidak memuat isi file, prompt mentah, atau respons
  model.
- Database hanya menyimpan ringkasan argumen yang teredaksi.

## 4. Risiko sisa

| ID | Severity | Risiko sisa | Mitigasi saat ini |
|---|---|---|---|
| R1 | Medium | TOCTOU pada komponen direktori induk path | resolusi + `O_NOFOLLOW` + verifikasi descriptor; belum `openat` per komponen |
| R2 | Medium | Tool non-kooperatif tetap berjalan setelah timeout | status `cancellation_pending`; tidak ada klaim berhenti |
| R3 | Low | Bukti audit tertua dihapus saat rotasi | manifest retensi; batas 4 berkas; tidak ada arsip eksternal |
| R4 | Low | Database tidak dienkripsi | izin `0600`, sandbox aplikasi, minimisasi data |
| R5 | Low | Deteksi kredensial berbasis pola dapat false negative | redaksi berlapis; konten mencurigakan dilewati |
| R6 | Low | Task manager tidak mengoordinasikan beberapa proses | desain single-process CLI; transaksi SQLite |
| R7 | Low | Approval pending lama tetap dapat disetujui setelah restart | TTL 1 jam; approval approved-unused menjadi expired |
| R8 | Info | Tidak ada autentikasi multi-user | aplikasi lokal single-user |

## 5. Uji keamanan yang dijalankan

- Traversal, absolute path, symlink file/direktori, nama khusus, dan TOCTOU
  edit: `tests/test_workspace_isolation.py`.
- Pembatalan sebelum mulai, saat tool kooperatif, tool non-kooperatif,
  timeout, dan cancel saat menunggu approval:
  `tests/test_cancellation.py`.
- Recovery task, expiry approval, replay, argumen berubah, database rusak:
  `tests/test_persistence.py`.
- Allowlist, konten kredensial, symlink, batas ukuran, dan tidak ada
  kemampuan tulis/shell: `tests/test_researcher_security.py`.
- Rotasi, manifest, izin file, dan redaksi audit:
  `tests/test_audit_retention.py`.
- Guard endpoint loopback dan integritas model:
  `tests/test_local_inference.py`.

Hasil suite lengkap: 285 PASS, 0 FAIL, 0 ERROR.

## 6. Uji yang tidak dijalankan

- Audit keamanan pihak ketiga.
- Fuzzing path dan parser.
- Uji multi-proses konkuren pada database yang sama.
- Soak test durasi panjang.
- Pengujian jaringan non-loopback (sengaja tidak dijalankan).
- Verifikasi sandbox Android dari sisi OS.

Status ini dicatat agar tidak ada klaim keamanan yang melebihi bukti.
