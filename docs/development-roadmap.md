# Development Roadmap

## Fase 0 - Audit

Status: SELESAI

- Memeriksa lingkungan Termux.
- Memeriksa proyek yang sudah ada.
- Mengidentifikasi komponen yang perlu dipertahankan.

## Fase 1 - Fondasi

Status: SELESAI

- Struktur direktori, `.gitignore`, `pyproject.toml`, dan dokumentasi awal.

## Fase 2 - Python Runtime

Status: SELESAI

- Package Python, konfigurasi, Task Manager, Agent Runtime, dan CLI.

## Fase 3 - Provider Adapter

Status: SELESAI

- Antarmuka provider, FreeLLMAPI opsional, LocalLLMProvider loopback,
  timeout/error, dan tanpa fallback otomatis.

## Fase 4 - Memory

Status: SELESAI

- SQLite persistent memory, working memory per task, batas ukuran, dan
  validasi data sebelum dipakai.

## Fase 5 - Tools dan Security

Status: SELESAI

- Tool Registry, Policy Engine, Approval Manager, Audit Logger, redaction,
  path guard, dan batas akses filesystem.

## Fase 6 - Agent Loop

Status: SELESAI

- Siklus plan, act, observe; batas iterasi; status task; penanganan error.

## Fase 7 - Verifier dan Testing

Status: SELESAI

- Verifier berbasis bukti, unit/integration/security/E2E test, dan pengujian
  kegagalan provider tanpa jaringan eksternal.

## Fase 8 - Model Lokal

Status: SELESAI DENGAN BATASAN VERIFIKASI

- llama.cpp Android ARM64, model GGUF, provider loopback, dan evaluasi lokal.
- Keterbatasan pembacaan tabel listener kernel dicatat pada
  `outputs/laporan-f8-final.md`.

## Fase 9 - Multi-Agent

Status: SELESAI

- Orchestrator tunggal.
- Planner, Researcher, Executor, Reviewer, Verifier.
- Kontrak pesan ketat, memory per task, approval terpusat, dan verifikasi
  independen.

## Fase 10 - Integrasi dan Optimasi

Status: SELESAI

- Integrasi CLI, AgentRuntime, AgentLoop, orchestrator, peran, tools,
  approval, policy, audit, task manager, memory, dan provider factory.
- Pengujian menyeluruh dengan mock.
- Optimasi RAM: satu agen aktif, batas konteks/output/antrean/log/database.
- Dokumentasi final dan laporan audit.

## Aturan perpindahan fase

Fase berikutnya dimulai setelah hasil fase sebelumnya diperiksa. Tidak boleh
menyatakan fase selesai tanpa bukti. Status `PASS_WITH_VERIFICATION_LIMITATION`
tetap dipertahankan untuk keterbatasan yang tidak dapat diuji di lingkungan
ini.
