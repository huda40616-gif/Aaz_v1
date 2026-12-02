# Laporan F11.1 — Isolasi Path Workspace

Tanggal: 2026-12-02
Proyek: `/data/data/com.termux/files/home/agentic-ai-zero`
Status: **PASS** (dengan batasan TOCTOU yang terdokumentasi)

## 1. Tujuan

Membatasi seluruh operasi filesystem agar tidak dapat membaca, menulis,
mengubah, atau membuat path di luar workspace yang disetujui.

## 2. Perubahan

### 2.1 `security/path_guard.py`

- Menambahkan `WorkspaceGuard` dengan root ter-resolusi.
- Validasi:
  - path kosong/whitespace ditolak;
  - path mengandung `\x00` ditolak;
  - panjang > 4096 ditolak;
  - path absolut di luar root ditolak;
  - traversal `..` yang keluar root ditolak;
  - root workspace tidak boleh menjadi target file;
  - `must_exist` untuk operasi yang memerlukan file.
- Containment memakai `os.path.commonpath`, bukan prefix string.
- `open_read()`:
  - `O_RDONLY`, `O_CLOEXEC`, `O_NOFOLLOW`;
  - verifikasi descriptor via `/proc/self/fd`.
- `open_exclusive()`:
  - `O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW`;
  - tidak menimpa file yang sudah ada.
- `resolve_accessible_path()` dan `resolve_within()` dipertahankan sebagai
  API kompatibel.

### 2.2 `tools/filesystem.py`

Seluruh operasi memakai satu guard:

- `read_file`
- `write_file`
- `edit_file`
- `create_directory`
- `list_directory`

Tambahan:

- pembacaan dan penulisan per chunk dengan pengecekan cancellation;
- batas baca/tulis 2 MB;
- `write_file` tidak menimpa;
- `edit_file` menyimpan backup di dalam workspace dan memverifikasi isi
  file sebelum `os.replace`;
- file sementara dibuat di direktori target dan diverifikasi descriptor.

### 2.3 `runtime/tool_registry.py`

- `create_default_registry(workspace)` meneruskan workspace eksplisit.
- Tool filesystem terdaftar dengan `supports_cancellation=True`.

### 2.4 CLI dan konfigurasi

- `Settings` menerima `AAZ_WORKSPACE`; path wajib absolut.
- CLI membuat `AgentRuntime(workspace=settings.workspace)`.

## 3. Bukti pengujian

Berkas: `tests/test_workspace_isolation.py` (10 tes) dan
`tests/test_filesystem.py` (6 tes).

Hasil yang diverifikasi:

| Kasus | Hasil |
|---|---|
| Path relatif normal | diterima |
| Traversal `../outside` | ditolak |
| Path absolut di luar workspace | ditolak |
| Symlink file keluar workspace | ditolak |
| Symlink direktori keluar workspace | ditolak |
| Symlink ke direktori sensitif | ditolak |
| Nama Unicode/karakter khusus | diterima di dalam workspace |
| File tidak ada | gagal aman |
| TOCTOU saat edit | perubahan terdeteksi, file tidak ditimpa |
| `write_file` pada file yang ada | ditolak |
| `list_directory` pada symlink keluar | ditolak |

Perintah:

```bash
python -B -m unittest tests.test_workspace_isolation -v
python -B -m unittest tests.test_filesystem -v
```

Hasil: seluruh tes lulus sebagai bagian dari suite 285 PASS.

## 4. Batasan

1. **TOCTOU komponen direktori induk.** Resolusi dan `O_NOFOLLOW` melindungi
   komponen akhir, dan descriptor diverifikasi bila `/proc/self/fd`
   tersedia. Implementasi belum memakai `openat` per komponen, sehingga
   penggantian direktori induk oleh symlink di antara resolusi dan operasi
   masih mungkin dalam kondisi balapan lokal.
2. **`os.replace` pada edit.** File target diverifikasi ulang sebelum
   replace, tetapi penggantian path adalah operasi terpisah.
3. **Workspace root harus ada.** Guard menolak root yang tidak tersedia;
   pembuatan workspace default dilakukan oleh `FileSystemTools`.
4. **Platform.** Verifikasi descriptor bergantung pada `/proc/self/fd`;
   bila tidak tersedia, guard kembali ke `O_NOFOLLOW` dan resolusi path.

## 5. Kesimpulan

Isolasi path workspace berfungsi untuk seluruh operasi filesystem dan
diuji terhadap traversal, path absolut, symlink, karakter khusus, serta
TOCTOU edit. Tidak ada jalur akses filesystem bebas yang tersisa di tool
default. Status: **PASS**, dengan risiko TOCTOU sisa yang tercatat.
