# Spesifikasi Desain `agenticai-zero` — Bridge Daemon Termux & Android IPC

Dokumen ini merangkum arsitektur dan pembaruan desain **AAZ Guided Bridge** (`org.agenticai.zero`) yang telah diselaraskan dengan perilaku runtime aktual di perangkat Android/Termux.

---

## 1. Gambaran Arsitektur & Direktori

Komunikasi antara aplikasi Android (`org.agenticai.zero`) dan daemon Termux (`bridge_daemon.py`) berlangsung secara asinkron melalui sistem berkas bersama tanpa socket/ADB:

- **Direktori IPC Bersama**: `/storage/emulated/0/guided_bridge/`
  - `inbox_prompt.txt` *(Android → Bridge)*: prompt masuk dari aplikasi. Awalan `/multi ` mengaktifkan mode multi-agent; selain itu dijalankan oleh zero-agent. Mendukung baris opsional `target: <path>`.
  - `status.json` *(Bridge → Android, atomik)*: status siklus hidup (`idle`, `starting_proxy`, `busy`, `done`, `error`), `ts` (UTC ISO-8601), `mode`, `step`, serta status kesehatan & PID `proxy`.
  - `events.jsonl` *(Bridge → Android, append-only)*: catatan kejadian JSON Lines (start, duplikat dilewati, fallback planner, revisi multi-agent, selesai/galat).
  - `response.md` *(Bridge → Android, atomik)*: hasil akhir berformat standar (`# Hasil`, ringkasan prompt 80 karakter, mode, durasi, serta bagian `## Jawaban` atau `## Galat`).
  - `processed/` *(arsip internal bridge)*: salinan prompt yang telah diproses bernama `YYYYMMDD-HHMMSS-<hash6>.txt` dengan pembersihan otomatis untuk berkas lebih tua dari 7 hari.
- **Direktori Kerja Termux**: `~/tmp/guided_bridge/`
  - `agents/<role>/opencode.json` (`zero`, `planner`, `executor`, `reviewer`)
  - `scripts/`
  - `logs/` (`bridge_daemon.log`, `freellmapi_proxy.log`)
  - `workspace/scratch/` (konteks per eksekusi multi-agent: `plan.json`, `step_<id>.md`, `review_<r>.md`)

---

## 2. Penyelarasan Runtime Terverifikasi

### A. Proxy Lokal `freellmapi` pada Port `3001`
- Proxy Node/tsx (`freellmapi/src/index.ts`) berjalan di `http://127.0.0.1:3001`, bukan port `3000`.
- `ProxyManager` memakai `PROXY_HEALTH` default ke `http://127.0.0.1:3001/health` (dapat di-override lewat variabel lingkungan `PROXY_HEALTH` / `PROXY_URL`).
- Saat proxy belum sehat, `ProxyManager` meluncurkan proses dengan `start_new_session=True`, melakukan pemeriksaan HTTP `GET`, dan menerapkan **backoff eksponensial** (`1s → 2s → 4s → ... → maks 60s`). Saat daemon berhenti, grup proses proxy dihentikan bersih via `SIGTERM` lalu `SIGKILL`.

### B. Autentikasi Provider `openai-compatible` (`apiKey`)
- Endpoint `http://127.0.0.1:3001/v1` mengharuskan `apiKey` terisi agar tidak gagal dengan galat `Invalid API key`.
- `ensure_agent_configs()` memastikan seluruh profil `agents/<role>/opencode.json` mengisi `options.apiKey` dan `settings.apiKey` serta `baseURL` ke port `3001`.
- Nilai kunci hanya disimpan di variabel lingkungan (`AAZ_PROXY_API_KEY` / `OPENAI_API_KEY`) atau konfigurasi lokal, dan **selalu disensor** (`***REDACTED***`) pada `bridge_daemon.log`, `events.jsonl`, `status.json`, dan `response.md`.

### C. Eksekusi Non-Interaktif `aaz-opencode` & Parser JSONL Aman
- Setiap pemanggilan agen memakai perintah:
  `aaz-opencode run --format json <prompt>`
  dengan `stdin=subprocess.DEVNULL` untuk mencegah `aaz-opencode` membuka TUI interaktif atau menggantung hingga `exit=143`.
- Keluaran stdout JSON Lines diparse oleh `parse_opencode_jsonl()` dengan mengambil `part.text` dari event bertipe `"type": "text"`. Baris rusak atau log non-JSON dihitung dalam `bad_lines` dan dilewati aman tanpa crash.

---

## 3. Alur Eksekusi Agen & Multi-Agent Revisi

1. **Watcher & Deduplikasi**:
   - Mengabaikan `inbox_prompt.txt` kosong/spasi.
   - Memindahkan berkas ke `processed/YYYYMMDD-HHMMSS-<hash6>.txt` agar tidak bertabrakan dalam detik yang sama.
   - Melewati pemrosesan ulang prompt identik secara berturut-turut (hash SHA-256).
2. **Mode Zero-Agent**:
   - Menjalankan satu kali `aaz-opencode run --format json` menggunakan profil `agents/zero`.
3. **Mode Multi-Agent (`/multi <tujuan>`)**:
   - **Planner (`agents/planner`)**: memecah tujuan menjadi daftar langkah JSON (mendukung `[...]` maupun `{"steps":[...]}`). Jika JSON planner tidak valid, daemon mencatat `planner_fallback_to_zero` ke `events.jsonl` dan otomatis fallback ke zero-agent.
   - **Executor (`agents/executor`)**: menjalankan setiap langkah berurutan sambil menyisipkan konteks langkah sebelumnya yang disimpan di `workspace/scratch/<run_id>/`.
   - **Reviewer (`agents/reviewer`)**: meninjau hasil dengan batas `MULTI_MAX_REVISIONS = 2`. Jika reviewer menolak atau meminta perbaikan (`approved: false`), daemon mengulang langkah yang ditandai pada `revise_steps` dengan masukan reviewer lalu meninjau ulang hingga disetujui atau mencapai batas 2 revisi.
4. **Penulisan Atomik & Penanganan Sinyal**:
   - Seluruh penulisan `status.json` dan `response.md` ditulis ke berkas `.tmp` terlebih dahulu lalu diganti atomik dengan `os.replace`.
   - `SIGTERM` dan `SIGINT` membatalkan proses anak secara bersih; jika sedang `busy`, daemon menulis keterangan pembatalan ke `response.md` dan mengembalikan `status.json` ke `idle` sebelum keluar.
