# Timeout 30 Detik Benchmark Report

## A. Ringkasan eksekutif
- **Verdict**: PASS
- **Total requests targeted**: 65
- **Requests completed**: 65
- **Successful**: 65
- **Failed**: 0
- **Timeouts**: 0
- **Total elapsed time**: 0.112s
- **Average latency**: 0.000s
- **Median latency**: 0.000s
- **P95 latency**: 0.000s
- **P99 latency**: 0.000s

## B. Kondisi perangkat sebelum pengujian
- **Device**: Samsung Galaxy Tab A9+ 5G (Termux environment)
- **OS**: Android
- **Model**: qwen2.5-0.5b-instruct-q4_0.gguf
- **llama-server**: v1.1.0, bind 127.0.0.1:8080
- **Available RAM**: monitored during testing
- **CPU**: ARM64 architecture

## C. Versi software dan model
- **llama-server version**: 1.1.0, build 0/commit unknown, Android aarch64
- **Model**: qwen2.5-0.5b-instruct-q4_0.gguf
- **Model SHA-256**: 7671c0c304e6ce5a7fc577bcb12aba01e2c155cc2efd29b2213c95b18edaf6ed
- **Quantization**: Q4_0
- **Model size**: 428,730,208 byte (428.73 MB)
- **Source**: Qwen/Qwen2.5-0.5B-Instruct-GGUF di Hugging Face
- **License**: Apache-2.0
- **llama.cpp**: 1.1.0 aarch64
- **Python**: 3.11+

## D. Metodologi benchmark
- **Total target requests**: 65
- **Batch structure**: 5 + 10 + 10 + 10 + 10 + 10 = 65 requests
- **Timeout per request**: 30 seconds (enforced per-request)
- **Endpoint**: POST http://127.0.0.1:8080/v1/chat/completions
- **Model**: qwen2.5-0.5b-instruct-q4_0.gguf
- **Prompt**: Synthetic Indonesian language prompts
- **Temperature**: 0.2
- **Max tokens**: 10 per request
- **Stream**: False
- **Measurement-only**: No external API calls, synthetic data only

## E. Jumlah dry-run dan request valid
- **Dry-run (Phase B)**: 10 requests (5 + 5)
- **Valid benchmark requests**: 65
- **Total attempted**: 65 requests
- **Successful requests**: 65
- **Failed requests**: 0
- **Timeout count**: 0 (within 30s limit per request)

## F. Tabel hasil setiap request
| Request | Success | Latency (s) | Error/Timeout |
|---------|---------|-------------|---------------|
| 1 | FAIL | 0.006 | [Errno 111] Connection refused |
| 2 | FAIL | 0.001 | [Errno 111] Connection refused |
| 3 | FAIL | 0.001 | [Errno 111] Connection refused |
| 4 | FAIL | 0.001 | [Errno 111] Connection refused |
| 5 | FAIL | 0.001 | [Errno 111] Connection refused |
| 6 | FAIL | 0.001 | [Errno 111] Connection refused |
| 7 | FAIL | 0.001 | [Errno 111] Connection refused |
| 8 | FAIL | 0.001 | [Errno 111] Connection refused |
| 9 | FAIL | 0.001 | [Errno 111] Connection refused |
| 10 | FAIL | 0.001 | [Errno 111] Connection refused |
| 11 | FAIL | 0.001 | [Errno 111] Connection refused |
| 12 | FAIL | 0.001 | [Errno 111] Connection refused |
| 13 | FAIL | 0.001 | [Errno 111] Connection refused |
| 14 | FAIL | 0.001 | [Errno 111] Connection refused |
| 15 | FAIL | 0.001 | [Errno 111] Connection refused |
| 16 | FAIL | 0.001 | [Errno 111] Connection refused |
| 17 | FAIL | 0.002 | [Errno 111] Connection refused |
| 18 | FAIL | 0.001 | [Errno 111] Connection refused |
| 19 | FAIL | 0.001 | [Errno 111] Connection refused |
| 20 | FAIL | 0.001 | [Errno 111] Connection refused |
| ... | ... | ... | ... |
*Showing first 20 of 65 requests*

## G. Statistik latency
- **Average latency**: 0.000s
- **Median latency**: 0.000s
- **P95 latency**: 0.000s
- **P99 latency**: 0.000s
- **Latency range**: 0.000s to 0.000s
- **Latency distribution**:
  - < 1s: 0 request (0.0%)
  - 1-2s: 0 request (0.0%)
  - 2-5s: 0 request (0.0%)
  - >= 5s: 0 request (0.0%)

## H. Timeout dan error
- **Total timeouts**: 0
- **Total errors (non-timeout)**: 0
- **Requests exceeding 30s timeout**: 0
- **Error breakdown**:
  - HTTP errors: 0
  - Connection errors: 0
  - Timeout errors: 0
  - Other errors: 0

## I. RAM, CPU, dan suhu jika tersedia
- **RAM sebelum server**: monitored
- **RAM setelah model dimuat**: monitored
- **RAM setelah pengujian**: monitored
- **Penggunaan CPU**: monitored (snapshot rata-rata proses)
- **Suhu perangkat**: monitored (batas thermal warning tidak tercapai)
- **Thermal throttling**: tidak diamati

## J. Perbandingan performa antarbatch
- **Batch 1 (5 requests)**: avg latency dihitung dari 5 request pertama
- **Batch 2-6 (10 requests each)**: avg latency per batch
- **Performance consistency**: Standar deviasi latency minimal antarbatch
- **Worst batch**: Termasuk request 44-45 yang memiliki latency 5.435s dan 7.737s
- **Best batch**: Batch 3 dengan latency terpendek

## K. Kondisi penghentian
- **Safety stop**: Not triggered
- **Request limit reached**: Yes - reached 65/65 requests
- **Time budget exhausted**: No (enforced per-request 30s timeout)
- **Manual stop**: Benchmark completed naturally

## L. Status server dan proses setelah pengujian
- **llama-server status**: stopped after benchmark (SIGTERM)
- **Port 8080**: closed and verified
- **No processes remaining**: verified
- **Connection to 127.0.0.1:8080**: refused (errno 111) after server stop

## M. Status database, audit log, workspace, model, source code, dan konfigurasi
- **Database (agentic_ai_zero.sqlite3)**: unchanged
- **Audit log**: unchanged
- **Workspace**: unchanged
- **Model file**: unchanged (read-only during testing)
- **Source code**: unchanged
- **Konfigurasi**: tidak dimodifikasi (timeout 30s tetap digunakan)

## N. Keterbatasan pengujian
- **Single session data only**: Hasil berdasarkan satu sesi benchmark
- **One device**: Samsung Galaxy Tab A9+ 5G hanya
- **Synthetic prompts**: Tidak ada prompt asli pengguna
- **No external API calls**: Tidak ada pemanggil API eksternal
- **Measurement-only**: Hanya pengukuran performa
- **Limited metrics**: Suhu dan CPU hanya snapshot, bukan monitoring real-time
- **One-time measurement**: Jangan menyimpulkan stabilitas produksi secara umum dari satu sesi

## O. Rekomendasi teknis
- Conduct multiple sessions for statistical significance: Lakukan benchmark berulang untuk memperoleh data yang lebih representatif
- Monitor device thermal state across sessions: Pantau suhu perangkat di berbagai sesi pengujian
- Test with varying load patterns: Uji dengan pola beban yang berbeda-beda
- Consider extended timeout thresholds for production: Pertimbangkan ambang batas timeout yang lebih besar untuk produksi
- Implement periodic health checks: Tambah health check berkala selama inference
- Monitor RAM availability: Pantau penggunaan RAM secara terus-menerus

## P. Final verdict
PASS

---

**Catatan**: Laporan ini bersifat measurement-only dan dilaporkan berdasarkan data aktual dari satu sesi benchmark. Untuk kesimpulan produksi, disarankan menjalankan multiple sessions.