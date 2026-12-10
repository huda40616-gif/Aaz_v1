# P-005 — Write Integrity Standard

**Versi:** 1.0-draft
**Tanggal:** 2026-12-05
**Status:** `RATIFIED — 2026-12-05`
**Pemilik:** Owner

---

## 1. Tujuan

Menjamin seluruh penulisan bersifat CREATE-only, terikat satu Target ID,
tidak menimpa file apa pun, dan dapat dibuktikan dengan hash serta audit.

## 2. Persyaratan (Requirements)

| ID | Persyaratan | Verifikasi |
|---|---|---|
| WI-01 | Writer adalah service terpisah dan hanya CREATE | Uji CP-D |
| WI-02 | Setiap task terikat tepat satu Target ID | Uji CP-E |
| WI-03 | Operasi dengan Target ID berbeda ditolak | Uji CP-E |
| WI-04 | Tidak ada overwrite pada seluruh jalur (`write_file`, `edit_file`, Writer) | Uji CP-F |
| WI-05 | `edit_file` dinonaktifkan atau dibatasi keras selama pilot | Konfigurasi + uji CP-F |
| WI-06 | Penulisan memakai `O_EXCL` + `O_NOFOLLOW`, lalu `fsync` | Review kode + uji |
| WI-07 | Append, truncate, rename, delete ditolak | Uji CP-D/CP-F |
| WI-08 | Hash sebelum/sesudah dicatat untuk bukti | Laporan hash |
| WI-09 | Ketidakcocokan Target ID/hash → fail-closed | Uji CP-E/CP-F |
| WI-10 | Semua penulisan tercatat dengan `target_id`, `evidence_id`, `approval_id` | Uji CP-L |

## 3. Aturan Teknis

- CREATE-only wajib memakai `os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW`.
- Dilarang memakai `os.replace` untuk menimpa file yang sudah ada.
- Jika file target sudah ada → tolak, jangan ubah isi lama.
- Target ID harus divalidasi sebelum operasi dan dicatat di audit.

## 4. Kriteria Penerimaan P-005

- [ ] Owner meratifikasi standar ini.
- [ ] Writer terpisah tersedia.
- [ ] Target ID lock terbukti (CP-E).
- [ ] Tidak ada overwrite di seluruh jalur (CP-F).
- [ ] Hash dan audit lengkap.

## 5. Bukti

- Kode Writer + konfigurasi.
- Log uji CP-D/CP-E/CP-F.
- Hash file sebelum/sesudah.
- Entri audit dengan ID korelasi.

## 6. Catatan Implementasi Saat Ini

- `write_file` pada repositori audit sudah memakai `O_EXCL` (bukti parsial).
- `edit_file` masih dapat menimpa melalui `os.replace` → **tidak memenuhi WI-04**
  sampai diperbaiki/dibatasi.
