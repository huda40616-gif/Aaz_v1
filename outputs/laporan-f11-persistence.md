# Laporan F11.3 — Persistensi Task dan Approval

Tanggal: 2026-12-02
Proyek: `/data/data/com.termux/files/home/agentic-ai-zero`
Status: **PASS**

## 1. Tujuan

Membuat task, approval, dan prepared action bertahan setelah restart tanpa
mengubah task yang tidak pasti menjadi sukses dan tanpa mengaktifkan
kembali approval lama secara otomatis.

## 2. Implementasi

### 2.1 `runtime/persistence.py`

Database: SQLite proyek (`Settings.database`), bukan database kedua.

Tabel:

- `tasks`
  - `task_id`, `description`, `status`, `created_at`, `updated_at`;
  - `result`, `parent_task_id`, `attempts`, `max_retries`;
  - `metadata_json`, `recovery_reason`.
- `approvals`
  - `approval_id`, `task_id`, `tool`, `reason`, `status`;
  - `created_at`, `decided_at`, `expires_at`, `consumed_at`;
  - `fingerprint`.
- `prepared_actions`
  - `approval_id`, `task_id`, `tool`;
  - `arguments_summary_json`, `fingerprint`, `created_at`.

Prinsip data:

- Argumen mentah tidak disimpan.
- Isi file/prompt tidak disimpan.
- Ringkasan argumen memuat key, path teredaksi, dan ukuran konten.
- Metadata diredaksi sebelum disimpan.
- File database dibuat dengan izin `0600`.
- Transaksi memakai `BEGIN IMMEDIATE`.

### 2.2 `runtime/task_manager.py`

Pemetaan recovery:

| Status terakhir | Status setelah start |
|---|---|
| `planning` | `recovery_required` |
| `waiting_approval` | `recovery_required` |
| `running` | `interrupted` |
| `cancellation_pending` | `interrupted` |
| `pending` | `pending`, masuk antrean, tidak dieksekusi otomatis |
| `completed`/`failed`/`cancelled` | tidak berubah |
| status tidak dikenal | `recovery_required` |

Task yang dipulihkan tidak menjalankan tool. `recover()` idempoten dan tidak
mengeksekusi apa pun.

Transisi status baru:

- `cancellation_pending`
- `interrupted`
- `recovery_required`

### 2.3 `security/approval.py`

- TTL default 1 jam.
- Status: `pending`, `approved`, `rejected`, `expired`.
- Approval `pending` yang melewati `expires_at` menjadi `expired`.
- Approval `approved` yang belum dipakai sebelum restart menjadi `expired`.
- Approval `rejected` tetap `rejected`.
- Approval `consumed` tidak dapat dipakai ulang.
- `consume()` memakai lock proses dan menandai `consumed_at` persisten.
- Fingerprint argumen mencegah perubahan argumen setelah approval.

### 2.4 `runtime/agent_runtime.py`

- Menerima `store` atau `database`.
- Memulihkan approval dan prepared action.
- Prepared action yang dipulihkan tidak memiliki argumen mentah dan tidak
  dapat dieksekusi otomatis; pengguna harus menyiapkan ulang.
- Approval yang sudah dikonsumsi dicatat agar tidak dapat dipakai kembali.

### 2.5 CLI

`runtime/cli.py` membuat runtime dengan database dan workspace dari
`Settings`, sehingga mode aplikasi persisten. Test/library tanpa database
tetap in-memory.

## 3. Bukti pengujian

Berkas: `tests/test_persistence.py` (17 tes).

Cakupan:

- izin database `0600`;
- task terminal bertahan;
- `running` → `interrupted`;
- `planning` dan `waiting_approval` → `recovery_required`;
- task `pending` dipulihkan tetapi tidak dieksekusi;
- status rusak → `recovery_required`;
- transisi tidak valid tidak dipersistenkan;
- approval pending bertahan restart;
- approval approved-unused menjadi expired;
- approval consumed tidak dapat dipakai ulang;
- approval rejected bertahan;
- approval kedaluwarsa ditolak;
- approval tidak dikenal ditolak;
- restart tidak mengulang eksekusi berbahaya;
- eksekusi yang sudah approved+used tidak diputar ulang;
- argumen berubah setelah approval ditolak;
- database non-SQLite gagal tertutup.

Hasil: seluruh tes lulus dalam suite 285 PASS.

## 4. Risiko sisa

| ID | Severity | Risiko |
|---|---|---|
| F11-P1 | Low | Database tidak dienkripsi; metadata task/approval dapat dibaca bila kontrol file/sandbox gagal. |
| F11-P2 | Low | Task manager tidak mengoordinasikan beberapa proses yang membuka database yang sama. |
| F11-P3 | Low | Approval pending lama tetap dapat disetujui setelah restart sampai TTL habis. |
| F11-P4 | Low | Prepared action yang dipulihkan tidak dapat dilanjutkan otomatis; ini disengaja (fail-closed) tetapi menambah langkah operator. |

## 5. Kesimpulan

Persistensi task/approval berfungsi, recovery tidak mengubah status tidak
pasti menjadi sukses, dan approval lama tidak menjadi izin otomatis.
Status F11.3: **PASS**, dengan risiko sisa Low yang terdokumentasi.
