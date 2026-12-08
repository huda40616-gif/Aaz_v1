# Arsitektur Agentic AI Zero

## 1. Gambaran umum

Agentic AI Zero adalah runtime Python modular untuk tugas agentic yang
mengutamakan keamanan dan berjalan pada Android/Termux dengan RAM terbatas.
Satu Orchestrator mengendalikan seluruh alur; agen peran tidak saling
memanggil dan tidak memiliki jalur eksekusi sendiri.

## 2. Lapisan sistem

### Orchestrator Layer

`agents/orchestrator.py` menyediakan satu `MultiAgentOrchestrator` dengan
peran:

- Orchestrator: mengendalikan urutan, batas iterasi, timeout, antrean,
  pembatalan, dan keputusan akhir.
- Planner: menghasilkan rencana JSON yang divalidasi ketat.
- Researcher: membaca sumber lokal di dalam root penelitian; read-only.
- Executor: satu-satunya peran yang dapat meminta eksekusi tool.
- Reviewer: memeriksa kelengkapan hasil secara deterministik.
- Verifier: memeriksa bukti audit secara independen dan read-only.

Komunikasi antaragen memakai `agents/contracts.py` dengan field tetap,
penolakan field asing/duplikat, batas ukuran, dan penolakan pola kredensial.

### Runtime Layer

- `runtime/agent_runtime.py`: menyiapkan, menyetujui, dan mengeksekusi
  tindakan melalui Policy Engine, Approval Manager, dan audit.
- `runtime/agent_loop.py`: loop percakapan single-agent.
- `runtime/task_manager.py`: status task, antrean FIFO berbatas,
  pembatalan, metadata retry, dan persistensi/recovery opsional. Dependency
  langkah dikelola Orchestrator.
- `runtime/cancellation.py`: token pembatalan kooperatif, deadline, dan
  pemetaan status `cancelled` vs `cancellation_pending`.
- `runtime/persistence.py`: skema SQLite untuk task, approval, dan prepared
  action pada database proyek yang sama dengan memory.
- `runtime/tool_registry.py`: registry tool dengan skema kebijakan dan
  dukungan cancellation.
- `runtime/cli.py`: chatbot dan perintah Multi-Agent.

### Provider Layer

Provider dipilih eksplisit melalui `AAZ_PROVIDER`:

- `llama_cpp` (default): `LocalLLMProvider`, hanya endpoint loopback.
- `freellmapi`: adapter eksternal, hanya aktif jika dikonfigurasi eksplisit.

Tidak ada fallback provider otomatis. Kegagalan provider dilaporkan sebagai
kegagalan task, bukan keberhasilan.

### Memory Layer

`memory/task_memory.py` menyimpan working memory per task dan persistent
memory SQLite:

- Partisi per `task_id`.
- Maksimum 64 key per task dan 8 KiB per nilai.
- Maksimum 1000 baris persistent; baris lama dipangkas.
- Key/nilai dengan pola sensitif ditolak.
- Persistent memory divalidasi ulang sebelum dipakai.

### Security Layer

- Policy Engine: allow / require approval / deny.
- Approval Manager: satu mekanisme approval untuk semua jalur; TTL,
  one-time use, dan persistensi opsional.
- Audit Logger: JSON Lines, redaksi, batas ukuran entri, rotasi bernomor,
  dan manifest retensi.
- Path Guard: resolver workspace untuk seluruh tool filesystem dan
  Researcher.
- Redaction: pola kredensial, key sensitif, dan token berentropi tinggi.

## 3. Alur kerja Multi-Agent

1. Pengguna menjalankan `/run` atau `/multi` dari CLI.
2. Orchestrator membuat task, memasukkannya ke antrean FIFO, lalu
   memprosesnya secara sinkron.
3. Planner menyusun rencana; parser menolak tool tak terdaftar, dependency
   tidak dikenal, siklus, field asing, dan output terlalu besar.
4. Jika rencana membutuhkan riset, Researcher membaca sumber lokal yang
   diizinkan dan menandai seluruh temuan sebagai data tidak tepercaya.
5. Executor meminta `AgentRuntime.prepare()`; Policy Engine menentukan
   allow atau require approval.
6. Tindakan yang memerlukan approval berhenti dan menunggu keputusan
   pengguna. Penolakan tidak pernah mengeksekusi tool.
7. Setelah seluruh langkah selesai, Reviewer memeriksa kelengkapan.
8. Verifier mencocokkan hasil dengan event audit nyata.
9. Task hanya menjadi `completed` jika Review dan Verifikasi PASS.

## 4. Batas eksekusi dan optimasi Android

- Maksimum 1 agen aktif; eksekusi paralel ditolak oleh konfigurasi.
- Maksimum 8 langkah rencana dan 8 iterasi per task.
- Batas waktu task dan per agen; timeout dilaporkan sebagai kegagalan.
- Retry hanya untuk tool baca, maksimum 3.
- Antrean task maksimum 100.
- Pesan antaragen maksimum 32 per task (dapat dikonfigurasi sampai 200).
- Output Planner maksimum 32 KiB; hasil tool diringkas tanpa isi mentah.
- Log audit diputar bernomor pada 2 MiB per berkas aktif; maksimum empat
  berkas (aktif + tiga backup) dan manifest retensi dicatat.
- SQLite persistent memory maksimum 1000 baris.
- Database task/approval memakai file SQLite proyek dengan izin 0600.

## 5. Batasan yang diketahui

- Timeout agen memakai thread daemon. Thread Python tidak dapat dihentikan
  paksa; tool yang sudah mulai berjalan dapat selesai setelah timeout.
  Tool yang tidak kooperatif dilaporkan sebagai `cancellation_pending`, bukan
  sebagai berhenti. Karena itu timeout tidak digunakan sebagai klaim
  keberhasilan.
- Pembatalan bersifat kooperatif: token diperiksa di antara operasi dan pada
  titik aman tool. Operasi I/O yang tidak memeriksa token tidak dapat
  diinterupsi di tengah panggilan sistem.
- Validasi path memakai resolusi dan `O_NOFOLLOW` pada komponen akhir,
  tetapi bukan `openat` per komponen; celah TOCTOU yang tersisa dicatat pada
  `docs/f11-security.md`.
- Eksekusi paralel belum diaktifkan karena risiko RAM pada perangkat uji.
- Verifikasi F8 untuk tabel listener kernel masih memiliki keterbatasan
  yang tercatat pada `outputs/laporan-f8-final.md`.
