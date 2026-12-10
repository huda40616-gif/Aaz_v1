# F11 — Arsitektur Keamanan dan Keandalan Operasional

Dokumen ini menjelaskan arsitektur perubahan F11 pada Agentic AI Zero.
Fokus F11 adalah isolasi path workspace, timeout/pembatalan kooperatif,
persistensi task/approval, perlindungan data Researcher, pengujian inference
lokal, dan audit keamanan.

## 1. Tujuan dan prinsip

- Fail-closed: path, approval, atau status yang tidak pasti tidak dianggap
  berhasil.
- Satu jalur eksekusi: seluruh tool filesystem melewati `AgentRuntime` dan
  `ToolRegistry`.
- Tidak ada klaim penghentian paksa: pembatalan hanya dinyatakan berhasil
  bila tool mengonfirmasi berhenti.
- Data sensitif tidak disimpan mentah ke database atau audit.
- Tidak ada daemon, autostart, atau listener non-loopback.

## 2. Lapisan isolasi workspace

### 2.1 `WorkspaceGuard`

`security/path_guard.py` menyediakan `WorkspaceGuard` yang menyimpan root
workspace ter-resolusi dan menolak:

- path kosong, terlalu panjang, atau mengandung `\x00`;
- path absolut di luar root;
- traversal `..` yang keluar root;
- symlink yang menunjuk keluar root;
- root workspace sebagai target file;
- path yang tidak ada saat operasi memerlukan keberadaan file.

Containment diperiksa dengan `os.path.commonpath` terhadap path yang sudah
diresolusikan, bukan perbandingan prefix string. Ini mencegah kasus
`/workspace-evil` dianggap berada di `/workspace`.

### 2.2 Operasi file aman

`FileSystemTools` memakai satu guard untuk seluruh operasi:

| Operasi | Guard | Catatan |
|---|---|---|
| `read_file` | `open_read` | `O_NOFOLLOW`, verifikasi descriptor, batas 2 MB |
| `write_file` | `open_exclusive` | `O_CREAT|O_EXCL|O_NOFOLLOW`, tidak menimpa |
| `edit_file` | `open_read` + backup + `os.replace` | deteksi perubahan sebelum replace |
| `create_directory` | `resolve` | path harus di dalam workspace |
| `list_directory` | `resolve` | symlink keluar tidak ditelusuri |

`open_read` dan `open_exclusive` memverifikasi descriptor melalui
`/proc/self/fd` bila tersedia. Ini mengurangi risiko symlink yang ditukar
setelah validasi. Komponen direktori induk tetap rentan terhadap TOCTOU
karena implementasi belum memakai `openat` per komponen; batasan ini
didokumentasikan pada `docs/f11-security.md`.

### 2.3 Resolusi default

`resolve_accessible_path()` memakai `workspace/` proyek sebagai default.
`create_default_registry(workspace)` meneruskan workspace eksplisit dari
`Settings.workspace`. Instansiasi library/test tanpa workspace tetap memakai
workspace proyek, bukan filesystem bebas.

## 3. Timeout dan pembatalan kooperatif

### 3.1 `CancellationToken`

`runtime/cancellation.py` menyediakan state:

- `active`
- `requested`
- `acknowledged`
- `failed`
- `completed`

`CancellationToken.check()` adalah titik aman tool. Saat dipanggil dan
pembatalan/deadline aktif, token menandai `acknowledged` lalu mengangkat
`CancellationRequested`. Deadline dipetakan ke `ExecutionTimeout` bila tool
berhenti secara kooperatif.

### 3.2 Eksekusi tool

`execute_with_token()` menjalankan callable di thread daemon dengan batas
waktu. Bila worker masih hidup setelah grace period, ia mengangkat
`CancellationPending` dan menandai token `failed`. Pemanggil tidak boleh
mengklaim tool sudah berhenti.

`ToolRegistry.call()` hanya meneruskan token ke handler yang terdaftar
dengan `supports_cancellation=True`. Tool filesystem memeriksa token di
antara chunk baca/tulis dan sebelum operasi.

### 3.3 Status runtime

`AgentRuntime.execute()` memetakan hasil:

| Kondisi | Status task |
|---|---|
| Selesai normal | `completed` |
| Dibatalkan sebelum mulai | `cancelled` |
| Tool mengakui pembatalan | `cancelled` |
| Tool belum berhenti | `cancellation_pending` |
| Deadline dan tool berhenti | `failed` |
| Error tool | `failed` |

`Orchestrator.cancel()` tidak langsung menyatakan task berhenti. Jika token
sudah diminta tetapi belum diakui, record menjadi `cancellation_pending`.
Setelah worker benar-benar berhenti dan mengakui token, status dapat menjadi
`cancelled`.

## 4. Persistensi task dan approval

### 4.1 Skema

`runtime/persistence.py` memakai database SQLite proyek yang sama dengan
memory (`Settings.database`). Tabel:

- `tasks`: id, deskripsi, status, waktu, hasil ringkas, parent, retry,
  metadata JSON, alasan recovery.
- `approvals`: id, task, tool, alasan, status, waktu, expiry, waktu
  konsumsi, fingerprint.
- `prepared_actions`: approval, task, tool, ringkasan argumen, fingerprint.

Argumen mentah dan isi file tidak disimpan. Ringkasan argumen diredaksi dan
hanya memuat key, path teredaksi, dan ukuran konten. File database dibuat
dengan izin `0600`.

### 4.2 Task manager

`TaskManager(store=...)` memuat task saat start. Status tidak pasti
dipetakan sebagai berikut:

| Status saat proses berhenti | Status setelah recovery |
|---|---|
| `planning` | `recovery_required` |
| `waiting_approval` | `recovery_required` |
| `running` | `interrupted` |
| `cancellation_pending` | `interrupted` |
| `pending` | tetap `pending`, masuk antrean, tidak dieksekusi otomatis |
| terminal | tidak berubah |

Task yang dipulihkan tidak pernah dianggap sukses dan tidak menjalankan tool
secara otomatis.

### 4.3 Approval

`ApprovalManager(store=...)` mempertahankan approval lintas restart dengan
aturan:

- approval `pending` yang kedaluwarsa menjadi `expired`;
- approval `approved` yang belum dipakai sebelum restart menjadi `expired`;
- approval yang sudah `consumed` tidak dapat dipakai ulang;
- approval `rejected` tetap `rejected`;
- `consume()` dilindungi lock proses dan menandai waktu konsumsi secara
  persisten.

Dengan demikian restart tidak mengubah approval lama menjadi izin otomatis.

## 5. Perlindungan data Researcher

`Researcher` tetap read-only dan tidak memiliki shell, registry, atau
kemampuan menulis. F11 menambahkan:

- allowlist root/sumber eksplisit (`allowed_sources`);
- denylist nama sensitif (`.env`, `credentials.json`, `id_rsa`, suffix
  kunci, part `.ssh`, `models`, dan sejenisnya);
- batas ukuran sumber (default 64 KiB) dan jumlah sumber (default 5);
- deteksi pola kredensial, assignment sensitif, dan token berentropi
  tinggi;
- redaksi excerpt sebagai lapisan terakhir;
- penandaan seluruh temuan sebagai `untrusted=True`;
- pertanyaan yang mengandung kredensial tidak dipakai sebagai token
  pencarian dan tidak ditulis ke temuan.

Konten yang terdeteksi memuat kredensial dilewati, bukan dikutip.

## 6. Audit dan redaksi

`AuditLogger` mencatat event JSON Lines dengan:

- redaksi key sensitif dan pola kredensial;
- batas 8 KiB per detail;
- rotasi bernomor pada 2 MiB;
- maksimum empat berkas (aktif + tiga backup);
- manifest retensi `audit.jsonl.retention.json`;
- izin file `0600`;
- pemotongan event tunggal yang melebihi batas rotasi.

Redaksi menangani pola token umum, bearer token, JWT, private key, assignment
kredensial, dan token berentropi tinggi. Deteksi berbasis pola tetap memiliki
batas; lihat `docs/f11-security.md`.

## 7. Integrasi runtime

- CLI membuat `AgentRuntime(database=Settings.database,
  workspace=Settings.workspace)` sehingga mode aplikasi persisten.
- Instansiasi library/test tanpa `store`/`database` tetap in-memory agar
  tidak mencemari database proyek.
- `Settings` menerima `AAZ_WORKSPACE` dan `AAZ_DATABASE`, keduanya wajib
  absolut.
- `MultiAgentOrchestrator` meneruskan token ke Executor dan memeriksa
  pembatalan di antara langkah.

## 8. Batasan arsitektur

- Thread Python tidak dapat dihentikan paksa.
- Cancellation bersifat kooperatif; tool non-kooperatif tetap berjalan
  sampai selesai atau proses berhenti.
- Validasi path belum memakai `openat` per komponen.
- Audit retention menghapus bukti lama secara terkendali.
- Database tidak dienkripsi; perlindungan mengandalkan izin file, sandbox
  aplikasi, dan minimisasi data.
- Eksekusi paralel tidak diaktifkan.
