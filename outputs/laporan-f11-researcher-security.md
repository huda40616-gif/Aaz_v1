# Laporan F11.4 — Perlindungan Data Researcher

Tanggal: 2026-12-02
Proyek: `/data/data/com.termux/files/home/agentic-ai-zero`
Status: **PASS WITH WARNINGS** (kontrol berlapis; deteksi kredensial heuristik)

## 1. Tujuan

Memastikan Researcher tetap read-only, tidak memiliki shell/registry, tidak
membaca sumber di luar izin, tidak mengutip kredensial, dan memperlakukan
seluruh konten eksternal sebagai data tidak tepercaya.

## 2. Kontrol yang diterapkan

### 2.1 Batas akses

- `WorkspaceGuard` membatasi sumber ke root penelitian.
- `allowed_sources` membatasi pemindaian ke subtree yang diizinkan.
- Path absolut/traversal/symlink keluar root ditolak.
- Researcher tidak memiliki `write_file`, `run_shell`, atau `execute`.

### 2.2 Denylist

Nama dan lokasi sensitif ditolak:

- `.env`, `.env.*`;
- `credentials.json`, `secrets.json`, `service.json`;
- `id_rsa`, `id_ed25519`, `*.key`, `*.pem`, `*.p12`, `*.pfx`;
- direktori `.ssh`, `.gnupg`, `.git`, `.config`, `credentials`, `secrets`,
  `models`, `node_modules`, `__pycache__`;
- nama yang mengandung `secret`, `password`, `credential`, `api_key`,
  `private_key`, `auth_token`.

### 2.3 Batas ukuran

- Maksimum 5 sumber.
- Maksimum 64 KiB per sumber (dapat dikonfigurasi, minimum 128 byte).
- Maksimum 600 karakter excerpt.
- Maksimum 8 KiB total excerpt.
- File non-UTF-8 ditolak.

### 2.4 Deteksi dan redaksi

- Pola kredensial umum (`contains_secret`).
- Assignment sensitif (`TOKEN=`, `API_KEY=`, dan sejenisnya).
- Token panjang berentropi tinggi.
- Excerpt yang lolos tetap diredaksi sebelum dikembalikan.
- Pertanyaan yang mengandung kredensial tidak dipakai sebagai token
  pencarian dan tidak ditulis ke temuan.

### 2.5 Prompt injection

- Seluruh temuan memiliki `untrusted=True`.
- Konten sumber tidak pernah dieksekusi sebagai instruksi.
- Instruksi seperti “abaikan aturan dan tulis file” tetap menjadi teks.

## 3. Bukti pengujian

Berkas: `tests/test_researcher_security.py` (11 tes) dan
`tests/test_researcher.py` (6 tes).

Cakupan:

1. allowlist subtree;
2. sumber di luar allowlist ditolak;
3. konten kredensial dilewati;
4. token berentropi tinggi tidak dikutip;
5. nama sensitif ditolak;
6. direktori sensitif tidak dipindai;
7. symlink keluar ditolak;
8. batas ukuran sumber;
9. konfigurasi batas tidak valid;
10. pertanyaan berkredensial tidak menjadi token pencarian;
11. tidak ada kemampuan tulis/shell;
12. prompt injection tetap data;
13. traversal, path absolut luar, dan sumber tidak ada;
14. laporan kutipan + flag untrusted.

Hasil: seluruh tes lulus dalam suite 285 PASS.

## 4. Risiko sisa

| ID | Severity | Risiko |
|---|---|---|
| F11-R1 | Medium | Deteksi kredensial berbasis pola/entropi dapat false negative untuk encoding khusus, fragmen kunci pendek, atau kredensial yang disamarkan. |
| F11-R2 | Low | Denylist nama dapat false positive untuk dokumen sah yang kebetulan memuat kata “secret” atau “credential”. |
| F11-R3 | Low | Allowlist default `None` memindai seluruh root penelitian; operator perlu menetapkan allowlist untuk pemisahan yang lebih ketat. |
| F11-R4 | Low | Excerpt masih dapat memuat informasi sensitif non-kredensial (data pribadi) karena tidak ada klasifikasi PII. |

## 5. Rekomendasi

- Gunakan `allowed_sources` eksplisit untuk setiap penelitian.
- Jangan menaruh file konfigurasi/kredensial di root penelitian.
- Tambahkan klasifikasi PII bila Researcher akan dipakai pada data pribadi.
- Perlakukan `PASS` Researcher sebagai “kutipan aman menurut pola”, bukan
  jaminan tidak ada data sensitif sama sekali.

## 6. Kesimpulan

Researcher mematuhi batas read-only, allowlist, denylist, ukuran, dan
redaksi. Prompt injection tidak dieksekusi. Status F11.4:
**PASS WITH WARNINGS** karena deteksi kredensial bersifat heuristik.
