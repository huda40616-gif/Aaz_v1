# Decisions Record — D-01 … D-12

**Tanggal keputusan:** 2026-12-05
**Pihak berwenang:** Owner
**Sarana keputusan:** sesi OpenCode (jawaban eksplisit "setuju" atas
rekomendasi D-01–D-12)
**Status:** `DECIDED — 11 APPROVED, 1 DEFERRED`

---

## 1. Keputusan

| ID | Topik | Keputusan | Catatan / syarat |
|---|---|---|---|
| D-01 | Coding runtime | `APPROVE` | OpenCode hanya alat koding, bukan sandbox. Isolasi Executor tetap T-107. |
| D-02 | MCP | `APPROVE` | Local-only, read-only, allowlist; default nonaktif. Aktivasi A-06. |
| D-03 | Router model | `APPROVE` | FreeLLMAPI kandidat; pilot default lokal. Eksternal butuh A-05. |
| D-04 | Fallback lokal | `APPROVE (BERSYARAT)` | llama.cpp + Qwen2.5 0.5B sebagai rancangan. Provenance/checksum GGUF wajib diverifikasi sebelum dipakai. |
| D-05 | LangGraph | `DEFER` | Ditunda sampai ada kebutuhan workflow durable. |
| D-06 | Writer | `APPROVE` | Writer terpisah, CREATE-only. |
| D-07 | Verifier | `APPROVE` | Verifier terpisah runtime/model/konteks. Pemisahan operasional belum terpenuhi. |
| D-08 | Platform | `APPROVE` | Tablet/Termux default; server lewat persetujuan terpisah. |
| D-09 | OpenClaw | `APPROVE` | Di luar cakupan governance. |
| D-10 | Batas pilot | `APPROVE` | 1 Task ID / 1 Target ID / 1 environment. |
| D-11 | Instalasi & jaringan | `APPROVE` | Tidak diizinkan sampai otorisasi terpisah. |
| D-12 | Ratifikasi gate | `APPROVE` | Gate hanya ditutup Owner berbasis bukti; tidak ada auto-closure. |

## 2. Batas Keputusan

Keputusan ini **hanya** menetapkan arah governance/desain. Secara eksplisit
**tidak** memberi izin untuk:

- instalasi paket atau perubahan sistem;
- akses jaringan/API eksternal atau FreeLLMAPI;
- aktivasi MCP;
- eksekusi CP/TC yang membutuhkan lingkungan uji;
- isolasi Executor atau perubahan runtime produksi melebihi A-03 offline;
- Controlled Pilot;
- rollback;
- akses produksi atau data pribadi;
- penutupan gate apa pun.

## 3. Keterbatasan Pencatatan

- Identitas legal Owner tidak dicatat pada sesi ini.
- Tidak ada tanda tangan kriptografis. Bila diperlukan, Owner dapat menambahkan
  tanda tangan/PGP pada salinan dokumen ini.
- `D-05` tetap `DEFERRED`, bukan `REJECTED`.

## 4. Dokumen Terkait

- `governance/OPEN_DECISIONS.md`
- `decisions/OPEN_DECISIONS_STATUS.md`
- `decisions/RATIFICATION_PACKET.md`
- `decisions/RATIFICATION_RECORD.md`
- `governance/GATES.md`
- `governance/STATUS.md`
- `governance/TASK_REGISTER.md`
