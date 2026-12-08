# Agentic AI Zero

Runtime Agentic AI ringan, modular, dan mengutamakan keamanan untuk
Android/Termux.

## Fitur

- Chatbot CLI dengan riwayat sesi dan input multiline.
- Agent Loop single-agent dengan batas iterasi.
- Model peran kanonis: Orchestrator, Planner, Build/Implementer,
  Explore/Auditor, Reviewer, dan Independent Verifier.
- Executor adalah komponen Runtime; Writer adalah service CREATE-only
  terpisah, bukan Markdown agent. Build profile saat ini proposal-only.
- Tindakan berisiko memerlukan approval; penolakan tidak mengeksekusi tool.
- Policy Engine, Tool Registry, audit teredaksi, dan path guard terbatas.
- Memory per task dengan batas ukuran dan validasi persistent memory.
- Provider lokal `llama.cpp` sebagai default; FreeLLMAPI hanya jika dipilih
  eksplisit. Tidak ada fallback otomatis.
- Eksekusi berurutan dengan antrean berbatas untuk keamanan RAM.

## Status role dan batas verifikasi

- Enam profil project-local OpenCode berada di `.opencode/agents/`; konfigurasi
  project menolak tool mutasi langsung, shell, external directory, dan akses
  provider non-loopback.
- Python Multi-Agent memiliki tahap Build proposal-only untuk `write_file`
  dan pemeriksaan proposal Reviewer sebelum Runtime meminta approval.
  `Researcher` tetap implementasi legacy untuk tugas Explore/Auditor; profil
  Markdown OpenCode tidak membuktikan runtime Python mengisolasi peran.
- ProcessVerifier memakai proses terpisah, tetapi UID dan akses filesystem
  masih sama. CP-H tetap `INCONCLUSIVE`; jangan menganggap ini isolasi OS atau
  Verifier independen yang telah diterima.
- Konfigurasi provider lokal bukan bukti server/model tersedia atau inference
  berhasil. GGUF dan server lokal belum diverifikasi.
- Semua gate tetap `OPEN`; proyek tetap `NOT_READY`.

## Aplikasi Android

`android-app/` berisi dashboard native Android **read-only** dengan fallback
mock dan klien IPC Unix-socket yang memverifikasi UID peer. IPC live belum
diaktifkan: server Runtime tidak autostart dan kedua UID pin belum
diprovisikan. Aplikasi tidak mengirim task/approval dan tidak memiliki izin
jaringan/penyimpanan. Lihat `android-app/README.md` dan
`docs/android-runtime-ipc.md`. Build perangkat belum diverifikasi karena
toolchain lokal tidak tersedia; workflow cloud tersedia tetapi belum dijalankan.

## Lingkungan

- Android melalui Termux, ARM64.
- Python 3.11 atau lebih baru.
- SQLite melalui modul bawaan Python.
- Tidak ada dependency Python eksternal.

## Menjalankan

    python -m runtime.cli

Lalu gunakan:

    /run <tujuan>      # task Multi-Agent
    /agents            # peran dan task aktif
    /progress <id>     # progres
    /result <id>       # hasil akhir
    /failures          # task gagal
    /approvals         # approval menunggu
    /tasks             # riwayat
    /cancel <id>       # pembatalan

## Provider

Default adalah model lokal loopback:

    export AAZ_PROVIDER=llama_cpp
    export LLAMA_CPP_BASE_URL=http://127.0.0.1:8080
    export AAZ_MODEL=nama-model-lokal

FreeLLMAPI hanya aktif jika `AAZ_PROVIDER=freellmapi` disetel eksplisit.
Proyek tidak membuat daemon, autostart, atau layanan jaringan.

## Status Kesehatan Provider (HealthStatus)

Status kesehatan provider dikelola oleh `security.health_monitor.HealthStatus`
sebagai sumber kanonis (*single source of truth*).

- `security/health_monitor.py` mendefinisikan `HealthStatus` (enum standar
  Python `Enum`, bukan `str, Enum`).
- `providers/registry.py` mengimpor `HealthStatus` dari
  `security.health_monitor` dan menggunakannya untuk `ProviderInfo.health_status`
  serta operasi kesehatan di `ProviderRegistry`.
- `router/smart_router.py` menggunakan `HealthStatus` yang sama untuk
  penyehatan provider dalam routing.

Aturan perbandingan:

- Direkomendasikan (enum-to-enum):

      if status == HealthStatus.HEALTHY:
          ...

- String melalui `.value`:

      if status.value == "healthy":
          ...

- Dilarang:

      if status == "healthy":
          ...

Alasan: karena `HealthStatus` adalah enum standar, membandingkan objek enum
langsung dengan string (contoh: `status == "healthy"`) dapat menghasilkan
perilaku yang tidak sesuai harapan. Selalu gunakan enum-to-enun atau `.value`.

- `runtime/`: runtime, task manager, provider client, CLI.
- `providers/`: adapter model lokal dan FreeLLMAPI.
- `memory/`: working dan persistent memory per task.
- `tools/`: implementasi tool filesystem.
- `security/`: policy, approval, audit, redaksi, path guard.
- `agents/`: agent loop, kontrak, peran Multi-Agent, orchestrator.
- `tests/`: unit, integration, security, dan E2E test dengan mock.
- `outputs/`: laporan F8, F9, F10, keamanan, pengujian, dan audit.

## Prinsip utama

1. Gratis semaksimal mungkin.
2. Provider dapat diganti tanpa fallback tersembunyi.
3. Tidak ada eksekusi shell bebas.
4. Tindakan berisiko memerlukan approval.
5. Verifikasi berdasarkan bukti; PASS hanya jika bukti tersedia.
6. Tidak mengungkap API key, token, atau isi file sensitif.

## Pengembangan

Lihat `docs/architecture.md`, `docs/usage.md`, `docs/security.md`, dan
`docs/development-roadmap.md`.
