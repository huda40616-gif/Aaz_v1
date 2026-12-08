# Panduan Penggunaan

## 1. Status

CLI chatbot, Agent Runtime, Agent Loop, provider lokal, dan Multi-Agent
F9/F10 sudah tersedia. Pengujian menggunakan mock dan fixture; tidak ada
provider eksternal yang dipanggil oleh test suite.

## 2. Persiapan lingkungan

    python --version
    python -c "import sqlite3; print(sqlite3.sqlite_version)"

Tidak ada dependency Python eksternal yang wajib dipasang.

## 3. Provider

Provider lokal adalah default:

    export AAZ_PROVIDER=llama_cpp
    export LLAMA_CPP_BASE_URL=http://127.0.0.1:8080
    export AAZ_MODEL=nama-model-lokal

Jalankan `llama-server` secara manual dan terpisah, hanya pada loopback.
Proyek ini tidak membuat layanan autostart atau daemon.

FreeLLMAPI hanya dipakai jika dipilih eksplisit:

    export AAZ_PROVIDER=freellmapi
    export FREELLMAPI_API_KEY=...   # jangan dicetak atau ditulis ke laporan

Tidak ada fallback otomatis dari provider lokal ke provider eksternal.

## 4. Menjalankan CLI

    python -m runtime.cli

Perintah chatbot:

- `/help`, `/status`, `/history`, `/clear`, `/new`, `/exit`, `/paste`.

Perintah Multi-Agent:

- `/run <tujuan>` atau `/multi <tujuan>`: menjalankan task.
- `/agents`: menampilkan peran dan task aktif.
- `/progress <task_id>`: progres langkah.
- `/result <task_id>`: hasil akhir task.
- `/failures`: daftar task gagal.
- `/approvals`: approval yang menunggu.
- `/tasks`: riwayat task.
- `/task <task_id>`: detail satu task.
- `/cancel <task_id>`: membatalkan task yang belum terminal.

Tindakan yang memerlukan approval akan menampilkan pratinjau. Hanya input
`y` yang menyetujui; input lain berarti menolak. Jika pratinjau gagal
diverifikasi, tindakan otomatis ditolak.

## 5. Workspace dan riset

Researcher hanya membaca file teks di dalam root penelitian (default
`workspace/`) dan menolak path traversal, symlink keluar root, file
sensitif, dan sumber yang memuat pola kredensial. Isi sumber diperlakukan
sebagai data tidak tepercaya, bukan instruksi sistem.

## 6. Status verifikasi

Setiap task memiliki status Review dan Verifikasi:

- `PASS`: bukti lengkap dan konsisten.
- `FAIL`: ada bukti yang menunjukkan kegagalan.
- `INCONCLUSIVE`: bukti tidak cukup untuk menyimpulkan.
- `NOT_RUN`: verifikasi belum dijalankan.

Task tidak ditandai `completed` jika salah satu status bukan `PASS`.

## 7. Pengujian

    TMPDIR="$PWD/workspace/test-tmp" python -B -m unittest discover -s tests -v

Test suite tidak memakai jaringan eksternal, model nyata, atau kredensial.
