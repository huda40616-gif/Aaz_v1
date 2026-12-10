# F11 — Operasional

Dokumen ini menjelaskan cara menjalankan, memverifikasi, dan memulihkan
Agentic AI Zero setelah perubahan F11.

## 1. Prasyarat

- Python 3.14 di Termux/Android ARM64.
- Model lokal: `models/qwen2.5-0.5b-instruct-q4_0.gguf`.
  - Ukuran: 428.730.208 byte.
  - SHA256: `7671c0c304e6ce5a7fc577bcb12aba01e2c155cc2efd29b2213c95b18edaf6ed`.
- `llama-server` dan `llama-cli` tersedia di `PATH`.
- Workspace dan database berada di dalam proyek atau path absolut yang
  disetujui.

## 2. Konfigurasi

| Variabel | Default | Keterangan |
|---|---|---|
| `AAZ_PROVIDER` | `llama_cpp` | `llama_cpp` atau `freellmapi` |
| `LLAMA_CPP_BASE_URL` | `http://127.0.0.1:8080` | wajib loopback numerik |
| `AAZ_WORKSPACE` | `<proyek>/workspace` | wajib absolut |
| `AAZ_DATABASE` | `<proyek>/data/agentic_ai_zero.sqlite3` | wajib absolut |
| `AAZ_TIMEOUT_SECONDS` | `30` | 1–120 |
| `AAZ_MAX_ITERATIONS` | `5` | 1–20 |
| `AAZ_LOG_LEVEL` | `INFO` | DEBUG/INFO/WARNING/ERROR |

Catatan:

- Mode `llama_cpp` tidak membaca `FREELLMAPI_API_KEY`.
- Jangan menyimpan kredensial di environment shell bersama.
- Jangan mengubah `AAZ_PROVIDER` ke `freellmapi` tanpa kebutuhan yang
  disetujui dan tanpa kuota/API eksternal.

## 3. Menjalankan aplikasi

```bash
cd /data/data/com.termux/files/home/agentic-ai-zero
python -B -m runtime.cli
```

Mode aplikasi membuat `AgentRuntime` dengan database dan workspace dari
`Settings`, sehingga task dan approval persisten. Instansiasi library/test
tanpa `store`/`database` tetap in-memory.

Perintah penting:

| Kebutuhan | Perintah |
|---|---|
| Status | `/status` |
| Jalankan task | `/run <tujuan>` atau `/multi <tujuan>` |
| Progres | `/progress <task_id>` |
| Hasil | `/result <task_id>` |
| Approval | `/approvals` |
| Daftar task | `/tasks` |
| Detail task | `/task <task_id>` |
| Batal | `/cancel <task_id>` |
| Kegagalan | `/failures` |

## 4. Menjalankan inference lokal

Gunakan hanya loopback. Contoh manual:

```bash
llama-server \
  -m models/qwen2.5-0.5b-instruct-q4_0.gguf \
  --host 127.0.0.1 \
  --port 8080 \
  -c 2048 \
  -t 4 \
  --no-webui
```

Aturan operasional:

1. Pastikan port 8080 bebas.
2. Jangan memakai `0.0.0.0`, IP LAN, atau hostname.
3. Jangan menaikkan context di atas 2048 untuk perangkat uji RAM terbatas.
4. Hentikan server setelah selesai.
5. Verifikasi port menolak koneksi setelah server berhenti.

Benchmark F11 dapat dijalankan ulang dengan:

```bash
python -B workspace/test-tmp/f11_benchmark.py
```

Skrip tersebut:

- menolak berjalan jika port 8080 sudah dipakai;
- menulis hasil mentah ke `outputs/f11-local-inference-raw.json`;
- menulis log server ke `workspace/test-tmp/`;
- menghentikan server sendiri;
- memverifikasi port tertutup.

Hasil F11 yang tercatat:

- startup ±12,7 detik;
- latensi request 0,87 / 0,39 / 0,38 detik;
- RSS server ±691–697 MB;
- 9 completion token, 44 prompt token;
- server berhenti dengan exit code 0;
- port 8080 menolak koneksi setelah stop.

## 5. Persistensi dan recovery

Database tunggal: `data/agentic_ai_zero.sqlite3` (dibuat otomatis, izin
`0600`).

Saat proses berhenti tidak normal:

| Status terakhir | Status setelah start |
|---|---|
| `planning` | `recovery_required` |
| `waiting_approval` | `recovery_required` |
| `running` | `interrupted` |
| `cancellation_pending` | `interrupted` |
| `pending` | `pending`, masuk antrean, tidak dieksekusi otomatis |

Tindakan operator:

1. Periksa task dengan `/tasks` atau `/task <id>`.
2. Jangan mengulang eksekusi yang memerlukan approval hanya berdasarkan
   status lama.
3. Siapkan ulang tindakan bila approval sudah `expired` atau argumen tidak
   tersedia setelah restart.
4. Task `recovery_required` memerlukan keputusan pengguna; tidak ada
   eksekusi otomatis.

Approval:

- TTL default 1 jam.
- Approval `approved` yang belum dipakai sebelum restart menjadi `expired`.
- Approval `consumed` tidak dapat dipakai ulang.
- Approval `pending` yang kedaluwarsa menjadi `expired`.

## 6. Audit

- Lokasi default: `logs/audit.jsonl`.
- Rotasi bernomor: `.1`, `.2`, `.3`.
- Maksimum 4 berkas (aktif + 3 backup).
- Batas 2 MiB per berkas.
- Manifest: `logs/audit.jsonl.retention.json`.
- Izin file: `0600`.

Operasi:

```bash
ls -l logs/
python - <<'PY'
from pathlib import Path
import json
p = Path("logs/audit.jsonl.retention.json")
print(json.loads(p.read_text(encoding="utf-8")))
PY
```

Jangan menyalin isi audit ke layanan eksternal. Jangan menambahkan kredensial
ke detail event.

## 7. Workspace

Semua tool filesystem dibatasi ke workspace:

- path relatif diselesaikan terhadap workspace;
- path absolut di luar workspace ditolak;
- symlink keluar workspace ditolak;
- `write_file` tidak menimpa file yang ada;
- `edit_file` membuat backup di dalam workspace dan menolak perubahan
  bersamaan.

Periksa workspace:

```bash
find workspace -maxdepth 2 -type f | head
```

Jangan menghapus model, database, log, atau data pengguna sebagai bagian
dari operasi rutin.

## 8. Troubleshooting

| Gejala | Pemeriksaan |
|---|---|
| `Path berada di luar workspace` | gunakan path relatif workspace atau path absolut di dalamnya |
| `File sudah ada` | gunakan `edit_file`, bukan `write_file` |
| `cancellation_pending` | tool belum berhenti; jangan anggap task selesai |
| Approval kedaluwarsa | siapkan ulang tindakan dan minta approval baru |
| `recovery_required` | periksa task; jangan ulangi eksekusi otomatis |
| `llama-server` gagal start | cek port 8080, model, dan `llama-server --help` |
| Port 8080 terbuka setelah uji | hentikan proses, verifikasi dengan koneksi loopback |
| Database rusak | jangan menimpa; simpan bukti dan pulihkan dari salinan yang disetujui |

## 9. Batas operasional

- Tidak ada daemon, autostart, atau service permanen.
- Tidak ada listener non-loopback.
- Tidak ada fallback provider otomatis.
- Tidak ada eksekusi paralel.
- Timeout dan pembatalan tidak menghentikan paksa thread/tool.
- Audit lama dihapus sesuai kebijakan rotasi.
