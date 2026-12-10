# Open Decisions Register — Tahap 2

**Versi:** 1.1
**Tanggal:** 2026-12-05
**Status:** `DECIDED BY OWNER — 2026-12-05 (11 APPROVED, 1 DEFERRED)`
**Pemilik keputusan:** Owner

---

## Aturan

- Status final D-01–D-12 dicatat di tabel dan `decisions/DECISIONS_RECORD.md`.
- Keputusan yang sudah final harus dipindahkan ke baseline (P-002) dengan
  referensi keputusan.
- Verifier tidak boleh mengisi atau mengubah status keputusan.

## Register

| ID | Keputusan | Opsi | Rekomendasi | Status |
|---|---|---|---|---|
| D-01 | Coding runtime | OpenCode / lain | OpenCode sebagai kandidat, **bukan sandbox** | `APPROVED` |
| D-02 | MCP | aktif terbatas / tidak aktif | Local-only, read-only, allowlist; default nonaktif | `APPROVED` |
| D-03 | Router model | FreeLLMAPI / lain | FreeLLMAPI sebagai kandidat router lokal; pilot default lokal | `APPROVED` |
| D-04 | Fallback lokal | llama.cpp+Qwen2.5 0.5B / lain | llama.cpp + Qwen2.5 0.5B (risiko rendah) | `APPROVED (BERSYARAT)` |
| D-05 | LangGraph | sekarang / ditunda | Ditunda | `DEFERRED` |
| D-06 | Writer | internal / service terpisah | Service terpisah, CREATE-only | `APPROVED` |
| D-07 | Verifier | in-process / terpisah | Terpisah runtime, model, konteks | `APPROVED` |
| D-08 | Platform | tablet-only / server Linux | Tablet-only default; server opsional | `APPROVED` |
| D-09 | OpenClaw | dalam / luar cakupan | Di luar cakupan governance | `APPROVED` |
| D-10 | Batas pilot | 1 task/target/env / lebih | 1 Task ID, 1 Target ID, 1 target, 1 env | `APPROVED` |
| D-11 | Instalasi & jaringan | diizinkan / tidak | Tidak diizinkan sampai otorisasi terpisah | `APPROVED` |
| D-12 | Ratifikasi gate | sekarang / setelah bukti | Setelah P-001…P-007 dan bukti tersedia | `APPROVED` |

## Keputusan Owner (dicatat 2026-12-05)

Keputusan dicatat melalui sesi OpenCode. Tidak ada tanda tangan kriptografis;
identitas legal tidak dicatat. Rincian dan batas keputusan ada di
`decisions/DECISIONS_RECORD.md`.

| ID | Keputusan | Catatan |
|---|---|---|
| D-01 | `APPROVE` | OpenCode bukan sandbox; isolasi Executor terpisah (T-107). |
| D-02 | `APPROVE` | MCP local-only, read-only, allowlist, default nonaktif; aktivasi A-06. |
| D-03 | `APPROVE` | FreeLLMAPI kandidat; pilot default lokal; eksternal butuh A-05. |
| D-04 | `APPROVE (BERSYARAT)` | Fallback lokal disetujui sebagai rancangan; provenance/checksum GGUF wajib diverifikasi sebelum dipakai. |
| D-05 | `DEFER` | LangGraph ditunda. |
| D-06 | `APPROVE` | Writer terpisah, CREATE-only. |
| D-07 | `APPROVE` | Verifier terpisah runtime/model/konteks. |
| D-08 | `APPROVE` | Tablet/Termux default; server lewat persetujuan terpisah. |
| D-09 | `APPROVE` | OpenClaw di luar cakupan governance. |
| D-10 | `APPROVE` | 1 Task / 1 Target / 1 environment. |
| D-11 | `APPROVE` | Instalasi/jaringan hanya dengan otorisasi terpisah. |
| D-12 | `APPROVE` | Gate hanya ditutup Owner berbasis bukti; tidak ada auto-closure. |

## Catatan

- Keputusan di atas tidak memberi izin instalasi, jaringan, MCP, pilot,
  rollback, atau akses produksi; itu tetap memerlukan otorisasi terpisah
  (A-04…A-08). A-03 hanya mencakup integrasi offline di working copy sesuai
  otorisasi tugas terpisah; tidak mencakup CP/gate.
- Keputusan tidak menutup gate apa pun; gate tetap `OPEN` sampai bukti lengkap
  dan keputusan Owner.
- Verifier tidak boleh mengisi atau mengubah status keputusan.
