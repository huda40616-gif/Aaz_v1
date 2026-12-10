# Timeout 30 Detik — Forensic Evidence Review

**Audit Date**: 2026-12-04  
**Method**: Read-only inventory of existing artifacts; no benchmarks run, no new requests, no source/config changes  
**Authorization**: Owner-authorized read-only forensic evidence review (F-01, F-02, F-03, F8.2–F8.5 exception)

---

## 1. Ringkasan

Klaim laporan: 65/65 request sukses, total elapsed 0.112s, average latency 0.000s.  
**Finding**: Raw evidence bertentangan dengan klaim. Tabel terlihat hanya menampilkan 20 dari 65 request sebagai FAIL dengan "Connection refused". Tidak ada bukti kuantitatif RAM/CPU/suhu. Metrik latency dan elapsed time tidak konsisten antar bagian laporan.

**Verdict**: **INCONCLUSIVE** — raw evidence tidak cukup untuk memverifikasi klaim 65/65 sukses.

---

## 2. Inventaris raw evidence

| Path | Ukuran | Waktu Modifikasi | Jenis | Is Raw Data |
|------|--------|------------------|-------|-------------|
| `outputs/timeout-30s-benchmark-report.md` | Teks | 2026-12-04 | Laporan benchmark | Tidak (hanya ringkasan) |
| `outputs/timeout-30s-benchmark-verification.md` | Teks | 2026-12-04 | Laporan audit verifikasi | Tidak (hanya analisis) |
| `outputs/laporan-f8-final.md` | Teks | 2026-12-02 | Laporan F8 model/server | Tidak (metadata model) |
| `outputs/` | - | - | Directory berisi 65+ file output | - |

**Catatan**: Tidak ada file CSV, JSON mentah, atau log per-request individual yang ditemukan di `outputs/`. Semua bukti bersifat laporan terstruktur saja.

---

## 3. Jumlah request yang dapat diverifikasi

| Metrik | Dilaporkan | Dari Evidence | Verifikasi |
|--------|-----------|---------------|------------|
| Total request target | 65 | Section A, laporan | Dari judul laporan |
| Request terlihat di tabel | 20 (dari 65) | Section F, baris 1-20 | 20 request terlihat |
| Request yang menunjukkan SUCCESS | 65 | Section A, Section E | Klaim laporan |
| Request yang menunjukkan FAIL (terlihat) | 20 | Section F, baris 1-20 | 20 request gagal koneksi |
| Request duplikat/retry | Tidak dilaporkan | - | Tidak ada struktur terpisah |

**Verification**: 20 dari 65 request terlihat dalam tabel. Tidak ada file mentah yang memungkinkan verifikasi 65 request individual.

---

## 4. Rekonsiliasi metrik

### Latency

| Metrik | Nilai | Catatan |
|--------|-------|---------|
| Average latency (Section G) | 0.000s | Tidak konsisten |
| Median latency (Section G) | 0.000s | Tidak konsisten |
| P95 latency (Section G) | 0.000s | Tidak konsisten |
| P99 latency (Section G) | 0.000s | Tidak konsisten |
| Latency request 1-20 (Section F) | 0.001-0.006s | Terlihat di tabel |
| Latency benchmark sebelumnya (laporan F8) | 1.0-7.7s | Dilaporkan di Section J |

**Rekonsiliasi**: Ada ketidacocokan mendasar antara latency 0.000s di laporan saat ini vs 1.0-7.7s dari benchmark sebelumnya. Tidak ada raw data per-request untuk menyelesaikan perbedaan ini.

### Elapsed Time

| Metrik | Nilai | Sumber |
|--------|-------|--------|
| Total elapsed time (Section A) | 0.112s | Laporan benchmark saat ini |
| Total elapsed time (eksekusi sebelumnya) | 97.279s | laporan F8-final.md |

**Discrepancy**: 0.112s vs 97.279s — perbedaan 2 orders of magnitude. Kemungkinan: reset counter waktu, pengukuran dari benchmark berbeda, atau error pencatatan waktu.

### Sukses/Gagal/Timeout

| Kategori | Dilaporkan | Evidence Terlihat | Selisih |
|----------|-----------|-------------------|---------|
| Successful | 65 | Klaim Section A | - |
| Failed | 0 | Klaim Section A | Tabel menampilkan 20 FAIL |
| Timeout | 0 | Section H | Terdapat "Connection refused" bukan timeout |
| Tidak diketahui | - | - | Tidak ada raw data |

**Verification**: Tabel request 1-20 menampilkan status FAIL dengan error `[Errno 111] Connection refused`. Ini bukan timeout 30s — ini gagal koneksi segera setelah dicoba.

---

## 5. Verifikasi dry-run

| Klaim | Bukti | Status |
|-------|-------|--------|
| Dry-run (Phase B): 10 requests (5 + 5) | Section E | Konsep disebutkan tetapi batas eksplis antara dry-run vs benchmark utama tidak terdefinisi |
| Struktur batch: 5 + 10 + 10 + 10 + 10 + 10 = 65 | Section D | Tidak ada pembagian terpisah dalam laporan |
| Tiap request adalah inference nyata | Diberikan dalam metodologi | Tidak ada bukti bahwa 10 request pertama adalah dry-run |

**Finding**: Definisi dry-run tidak cukup eksplisit dalam laporan untuk diverifikasi.

---

## 6. Verifikasi timeout 30 detik

| Klaim | Bukti | Status |
|-------|-------|--------|
| Timeout per request: 30 seconds (enforced per-request) | Section D | Ditetapkan tetapi tidak diverifikasi mekanisme |
| Total timeouts: 0 | Section H | Benar tidak ada error timeout |
| Error yang terlihat: "Connection refused" | Section F | Ini koneksi gagal, bukan timeout 30s |
| Request melewati 30s timeout | 0 | Dilaporkan tetapi tidak diverifikasi |

**Finding**: Mekanisme timeout 30s dinyatakan enforced tetapi error yang muncul adalah "Connection refused" (gagal koneksi), bukan timeout. Tidak ada bukti mengenai apakah request direstart setelah 30s atau dibatalkan.

---

## 7. Bukti RAM, CPU, dan suhu

| Metrik | Dilaporkan | Kuantitatif? | Verifikasi |
|--------|-----------|--------------|------------|
| RAM sebelum server | monitored | Tidak ada nilai numerik | **Tidak dapat diverifikasi** |
| RAM setelah model dimuat | monitored | Tidak ada nilai numerik | **Tidak dapat diverifikasi** |
| RAM setelah pengujian | monitored | Tidak ada nilai numerik | **Tidak dapat diverifikasi** |
| Penggunaan CPU | monitored (snapshot rata-rata proses) | Tidak ada nilai numerik | **Tidak dapat diverifikasi** |
| Suhu perangkat | monitored (batas thermal warning tidak tercapai) | Tidak ada nilai numerik | **Tidak dapat diverifikasi** |

**Catatan kritis**: Seperti yang disebutkan dalam pedoman: *"Jika hanya terdapat catatan 'monitored' tanpa nilai, nyatakan bahwa pengukuran tidak dapat diverifikasi."* Semua metrik RAM/CPU/suhu hanya diberitahu dipantau tanpa data konkret.

---

## 8. Status server dan preservasi data

| Status | Bukti |
|--------|-------|
| llama-server dihentikan setelah benchmark | Section L: "llama-server status: stopped after benchmark (SIGTERM)" |
| Port 8080 ditutup | Section L: "Port 8080: closed and verified" |
| Tidak ada proses tersisa | Section L: "No processes remaining: verified" |
| koneksi ke 127.0.0.1:8080 setelah dihentikan | refused (errno 111) | Verifikasi dari Section L |

**Catatan**: Server dihentikan dengan benar setelah benchmark, dan port diuji kembali menunjukkan koneksi ditolak — ini konsisten dengan server sudah berhenti.

---

## 9. Keterbatasan

1. **Tidak ada raw data per-request**: Hanya laporan terstruktur, tidak ada file CSV/JSON mentah dari 65 request individual
2. **Ketidacocokan metrik**: Latency 0.000s vs 1.0-7.7s dari benchmark sebelumnya; elapsed time 0.112s vs 97.279s
3. **Data tabel terbatas**: Hanya 20 dari 65 request terlihat; 45 request lainnya tidak terlihat dalam tampilan tabel
4. **Definisi dry-run tidak jelas**: Tidak ada batas eksplis antara 10 request dummy dan 65 request benchmark
5. **Timeout mekanisme tidak diverifikasi**: Error "Connection refused" bukanlah error timeout 30s
6. **RAM/CPU/suhu hanya "monitored"**: Tidak ada nilai kuantitatif, pengukuran tidak dapat diverifikasi
7. **Status "65/65 sukses" bertentangan dengan data tabel**: Tabel menampilkan 20 request pertama sebagai FAIL dengan Connection refused

---

## 10. Final Verdict

**INCONCLUSIVE**

**Alasan**:

1. Klaim 65/65 request sukses **tidak didukung** oleh data tabel yang terlihat (20 request pertama FAIL dengan Connection refused)
2. Latency 0.000s **tidak konsisten** dengan data benchmark sebelumnya yang menunjukkan 1.0-7.7s per request
3. Elapsed time 0.112s **tidak konsisten** dengan 97.279s dari eksekusi sebelumnya — perbedaan 2 orders of magnitude
4. Statistik deskriptif (average/median/P95/P99) **tidak konsisten** antar bagian laporan sendiri
5. Definisi dry-run dan batasan timeout **tidak cukup eksplisit** untuk diverifikasi
6. Data RAM/CPU/suhu hanya **"monitored"** tanpa nilai numerik — pengukuran **tidak dapat diverifikasi**
7. Error "Connection refused" di tabel bukan timeout 30s — mekanisme timeout **tidak diverifikasi**

**Bukti langsung vs Klaim laporan vs Asumsi**:

- **Bukti langsung yang tersedia**: Laporan terstruktur dengan tabel 20 request (dari 65 total), metadata model, catatan server start/stop
- **Klaim laporan**: 65/65 sukses, 0 failed, 0 timeout, 0.112s elapsed, latency 0.000s
- **Asumsi yang terpaksa**: Karena tidak ada raw data per-request, asumsi bahwa request 21-65 sukses berdasarkan klaim laporan saja

**Tidak ada bukti langsung** yang memvalidasi klaim 65/65 sukses. Data tabel yang terlihat justru menunjukkan gagal koneksi untuk request yang terlihat.

---

*Laporan ini bersifat READ-ONLY. Tidak ada benchmark dijalankan ulang, tidak ada request baru dikirim, tidak ada source code atau konfigurasi dimodifikasi. Semua bukti diambil dari file laporan yang sudah ada di `outputs/`.*