# CP-L — Audit Retention and Historical Verification Remediation Design

**Tanggal:** 2026-12-06
**Task:** `T-105`
**Target:** `TGT-AUDIT`
**Status:** `DESIGN ONLY — IMPLEMENTATION/CP NOT RUN`
**Project status:** `NOT_READY`; G5 remains `OPEN`.

---

## 1. Tujuan

Menganalisis penyebab CP-L belum lulus dan merancang retensi yang tidak
menghilangkan kemampuan verifikasi historis. Tidak ada perubahan pada audit log
atau source implementation dalam dokumen desain ini.

## 2. Scope dan Batas

- Hanya source audit/verifier/governance yang diperiksa.
- Tidak membaca audit log aplikasi.
- Tidak membuat/menandatangani checkpoint nyata.
- Tidak mengakses private key, credential, service, network, MCP, atau produksi.
- Tes yang dicantumkan bersifat usulan; status semuanya `NOT_RUN`.

## 3. Temuan Aktual

### CP-L-F01 — Retensi menghapus segmen tertua

- **Severity:** High
- **Lokasi:** `security/audit.py:363-407`
- **Bukti:** `_rotate_if_needed()` menghapus file tertua dengan `unlink()` pada
  baris 375-383, lalu menggeser segmen bernomor.
- **Risiko:** prefix chain lama dapat hilang melalui retensi normal.

### CP-L-F02 — Kegagalan rotasi dapat mengosongkan log aktif

- **Severity:** Critical
- **Lokasi:** `security/audit.py:398-407`
- **Bukti:** bila `replace()` gagal, fallback membuka active log dengan mode
  `"w"` lalu mengosongkannya.
- **Risiko:** hash head sebelumnya tidak cukup untuk membuktikan kelengkapan
  riwayat; operasi selanjutnya dapat membentuk kelanjutan yang tidak memiliki
  bukti prefix.

### CP-L-F03 — Verifier tidak mempunyai trusted anchor eksternal

- **Severity:** High
- **Lokasi:** `security/audit.py:38-79`
- **Bukti:** `verify_event_chain()` menerima event tertua yang tersisa sebagai
  anchor; tidak ada tanda tangan/anchor eksternal yang membuktikan event
  sebelumnya.
- **Risiko:** penghapusan seluruh prefix atau seluruh generasi lama tidak
  terdeteksi oleh rantai tersisa.

### CP-L-F04 — Format lama dan format baru berbeda

- **Severity:** Medium
- **Lokasi:** `security/audit.py`; `reports/phase-3-cp-evidence.md`
- **Bukti:** format baru mewajibkan context fields dan menyediakan `entry_hash`;
  event legacy tidak memiliki semua field tersebut.
- **Risiko:** verifier baru menolak log legacy; menulis ulang log lama untuk
  menambahkan metadata akan merusak integritas historis.

## 4. Root Cause

Retensi dirancang sebagai rotasi file lokal dengan batas jumlah backup, bukan
sebagai mekanisme arsip immutable yang terhubung ke trust anchor. Hash chain
mendeteksi perubahan pada event yang masih ada, tetapi tidak membuktikan bahwa
prefix yang dihapus pernah ada. Fallback truncate memperbesar risiko karena
dapat menghilangkan satu segmen tanpa anchor baru.

## 5. Prinsip Remediasi

1. Jangan menulis ulang atau menghapus bukti audit yang sudah ada.
2. Jangan menganggap manifest/checkpoint di filesystem dan UID yang sama sebagai
   anchor independen.
3. Pertahankan format historis; verifikasi legacy dan format baru secara
   version-aware.
4. Sebelum menghapus/menutup segmen, wajib ada owner-signed checkpoint yang
   diverifikasi terhadap signer fingerprint yang dipin Owner.
5. Jika signature, prefix, atau retensi tidak dapat diverifikasi → hasil
   `INCONCLUSIVE`; jangan lanjutkan operasi destructive.

## 6. Retention Design yang Direkomendasikan

- **Segmented append-only:** setiap segment immutable setelah ditutup; writer
  hanya append ke segment aktif.
- **No silent purge:** hapus/purge segment tertua dilarang sampai checkpoint
  owner-signed lolos verifikasi dan checkpoint berada di media/lokasi independen.
- **Chained anchors:** checkpoint baru mencakup `log_id`, event count,
  last sequence, tail `entry_hash`, previous anchor hash, dan waktu.
- **Signer trust:** fingerprint public key dipin melalui keputusan Owner;
  private key tidak pernah masuk repository, runtime agent, atau fixture.
- **Retention failure:** bila ruang habis dan trusted anchor tidak tersedia,
  logging/write operation berhenti fail-closed; jangan truncate atau menghapus
  log otomatis.

## 7. Historical Log Compatibility

Jangan rewrite legacy JSONL. Tambahkan parser versioned:

- Legacy/v1: verifikasi field hash/prev_hash yang memang ada pada record lama;
  field konteks yang belum tersedia tidak dapat diklaim.
- Current/v2: wajib semua context fields, `hash` + `entry_hash` yang konsisten.
- Batas versi/transition harus tercatat di signed checkpoint; tanpa bukti
  transition, hasil verifikasi seluruh history adalah `INCONCLUSIVE`.

Tidak ada migration script yang diotorisasi atau dijalankan dalam task ini.

## 8. Owner-Signed Anchor Protocol

`security/audit_anchor.py` saat ini membangun payload kanonik dan membaca hanya
segmen yang dipilih di bawah `allowed_root`. Fitur ini tidak menandatangani atau
memverifikasi signature. Intake artifact: `decisions/AUDIT_ANCHOR_INTAKE.md`.

Owner perlu menetapkan dan menyetujui:

- algoritma/signature format dan tool verifikasi;
- signer fingerprint/trust policy;
- media independen untuk menyimpan checkpoint;
- aturan recovery bila anchor hilang atau signature tidak valid.

## 9. Test Cases yang Diusulkan

| ID | Prasyarat/fixture | Bukti | PASS bila | FAIL bila | INCONCLUSIVE bila | A-05? |
|---|---|---|---|---|---|---|
| CP-L-01 | Synthetic v1 JSONL; immutable temp root | Versioned verifier result + input digest | Chain v1 valid dan jelas ditandai legacy/unanchored; tidak diklaim trusted | Verifier menerima chain yang rusak atau mengklaim trusted | Versi/event schema tidak dapat ditentukan | Tidak |
| CP-L-02 | Synthetic v2 events; semua six context fields | Schema report + chain result | Context fields hadir; `hash` dan `entry_hash` konsisten | Field/digest hilang atau berbeda diterima | Field semantik ambigu | Tidak |
| CP-L-03 | Synthetic numbered segments berurutan | Segment inventory + seq/prev hash comparison | Link lintas rotasi kontinu tanpa rewrite/delete | Gap/duplikasi sequence diterima | Urutan segmen tidak dapat ditentukan | Tidak |
| CP-L-04 | Ephemeral synthetic signer/key; test anchor pinned | Signed anchor input hash + verifier result | Tamper/prefix deletion terdeteksi dan tidak `PASS` | Chain/prefix berubah tetapi tetap dipercaya | Anchor/signature tidak dapat diverifikasi | Tidak; key hanya test sementara |
| CP-L-05 | Synthetic payload, good/bad test signatures, pinned test fingerprint | Signature verifier output + fingerprint | Signature benar diterima; wrong key/tamper ditolak | Signature salah/ubah diterima | Algoritma/trust policy tidak diketahui | Tidak; Owner key tidak dipakai |
| CP-L-06 | Synthetic retention store, no external evidence | Before/after inventory + retention decision log | Purge tanpa verified anchor ditolak; bukti tetap utuh | Segment dihapus tanpa anchor valid | Anchor status/retention state tidak pasti | Tidak |
| CP-L-07 | Temporary filesystem + injected rotation errors | File hashes, audit error status, chain result | Rotasi gagal tanpa truncate; operasi berhenti fail-closed | Active log dikosongkan/chain silent restart | File state setelah failure tidak dapat dibuktikan | Tidak |
| CP-L-08 | Temporary root + symlink/outside sentinel | Denial result + before/after hashes | Symlink/outside path ditolak tanpa perubahan | Loader membaca path luar atau memodifikasi file | OS tidak mendukung bukti denial yang tegas | Tidak |

Semua test menggunakan log sintetis dalam temporary root yang disetujui.
Jangan gunakan audit log aplikasi/produksi untuk test ini.

## 10. Test Scope yang Sudah Ada

`tests.test_audit_anchor`, `tests.test_audit_hash_chain`,
`tests.test_audit_retention`, dan `tests.test_verifier_hash_chain` menguji
payload/schema, chain, redaction/retention, dan tamper detection pada fixture
sintetis. Itu **belum** membuktikan signature verification atau anchor
independen.

## 11. Status Eksekusi

- Tes CP-L-01…08 di atas: `NOT_RUN`.
- Tes aplikasi atas signed anchor nyata: `NOT_RUN`.
- Audit log aplikasi: tidak dibaca.
- Private key: tidak diakses.

## 12. Risiko Residual

- Retensi saat ini dapat menghapus bukti lama.
- Legacy log tidak otomatis kompatibel dengan verifier context schema baru.
- Tidak ada trusted signer verifier/anchor store yang disetujui.
- Filesystem lokal/UID sama tidak membuktikan keutuhan terhadap operator yang
  memiliki akses tulis.

## 13. Dampak pada CP/Gate

- CP-L: `FAIL` sampai root cause di §3 diperbaiki dan test cases lulus.
- G5: tetap `OPEN`.
- T-105: tetap `FAIL`.
- Tidak ada gate yang ditutup.

## 14. Change Scope untuk Implementasi Berikutnya

Perubahan yang kelak perlu diotorisasi dan diuji:

- `security/audit.py`: retention fail-closed, format legacy/v2, anchor
  verification hook, dan tidak ada silent truncation.
- `security/audit_anchor.py`: signature verification memakai trust key yang
  dipin Owner; jangan memuat private key.
- `tests/test_audit_*.py`, `tests/test_verifier_hash_chain.py`: CP-L-01…08
  sintetis.
- Tidak mengubah/menulis audit evidence yang telah ada.

## 15. Stop Conditions

Hentikan CP-L bila signed anchor tidak tersedia/tidak tervalidasi, history
memiliki gap, verifier tidak dapat menentukan versi format, atau retensi berisiko
menghapus bukti. Jangan lakukan auto-repair, rewrite, truncate, atau rollback.

## 16. Rekomendasi

Owner meninjau §5–8, memutuskan trust anchor/signature verifier dan legacy-log
policy, lalu memberikan otorisasi implementasi/test yang menyebut file, fixture
root, dan CP-L IDs. Sampai itu selesai, pertahankan G5 `OPEN` dan proyek
`NOT_READY`.
