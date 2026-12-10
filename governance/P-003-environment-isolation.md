# P-003 — Environment Isolation Standard

**Versi:** 1.0-draft
**Tanggal:** 2026-12-05
**Status:** `RATIFIED — 2026-12-05`
**Pemilik:** Owner

---

## 1. Tujuan

Menetapkan syarat minimum lingkungan PoC/pilot agar terpisah dari repositori
utama, FreeLLMAPI, konfigurasi global, data pribadi, dan credential.

## 2. Persyaratan (Requirements)

| ID | Persyaratan | Verifikasi |
|---|---|---|
| ISO-01 | Root kerja terpisah (mis. `~/agentic-ai-zero-pilot-work` atau `/tmp/agentic-ai-zero-pilot/`) | `pwd` + path log |
| ISO-02 | `HOME`, `XDG_CONFIG_HOME`, `TMPDIR`, `OPENCODE_CONFIG` terpisah | `env` snapshot |
| ISO-03 | Tidak membaca/menulis `~/agentic-ai-zero`, `~/freellmapi` | Log akses |
| ISO-04 | Tidak membaca config global Termux/OpenCode | Log akses |
| ISO-05 | Tidak ada `.env`, token, key, credential, atau secret store | Pemindaian + redaksi |
| ISO-06 | Data uji sintetis; tanpa data pribadi | Daftar fixture |
| ISO-07 | Jaringan hanya loopback `127.0.0.1`; tanpa provider eksternal | Log endpoint |
| ISO-08 | MCP (jika aktif) local-only, read-only, allowlist | Konfigurasi |
| ISO-09 | Audit terpisah dari `logs/audit.jsonl` proyek | Path audit |
| ISO-10 | Source proyek dapat di-bind read-only | Mount/permission |
| ISO-11 | Isolasi proses (container/proot) bila tersedia | Bukti proses |
| ISO-12 | Jika isolasi tidak dapat dibuktikan → berhenti | Catatan stop |

## 3. Desain Lingkungan (ringkas)

- Working copy terpisah untuk kode dan governance.
- Direktori output, audit, dan temp khusus pilot.
- Tidak ada symlink keluar root pilot.
- Model lokal hanya diakses via `127.0.0.1`.
- Tidak ada auto-start service saat boot.

## 4. Kriteria Penerimaan P-003

- [ ] Owner meratifikasi standar ini.
- [ ] Seluruh ISO-01…ISO-12 terbukti pada lingkungan uji (bukan hanya desain).
- [ ] Uji CP-I dan CP-K lulus.
- [ ] Tidak ada akses ke repo utama/FreeLLMAPI/config global/data pribadi.

## 5. Bukti

- Snapshot `env` dan path.
- Log akses filesystem dan jaringan.
- Konfigurasi MCP/model.
- Hasil uji CP-I/CP-K.

## 6. Catatan

Dokumen ini adalah **standar**, bukan bukti bahwa lingkungan sudah dibuat.
