# Laporan F11.5 — Inference Lokal dan Benchmark RAM Android

Tanggal: 2026-12-02
Proyek: `/data/data/com.termux/files/home/agentic-ai-zero`
Status: **PASS** (pengujian nyata pada perangkat, cakupan terbatas)

## 1. Lingkungan

- Platform: Android/Termux ARM64.
- Python: 3.14.10.
- `llama-server` dan `llama-cli`: tersedia di
  `/data/data/com.termux/files/usr/bin/`.
- Model: `models/qwen2.5-0.5b-instruct-q4_0.gguf`.
- Ukuran model: 428.730.208 byte.
- SHA256:
  `7671c0c304e6ce5a7fc577bcb12aba01e2c155cc2efd29b2213c95b18edaf6ed`.
- Tidak ada API eksternal, FreeLLMAPI, atau unduhan model.

## 2. Guard endpoint

`providers/local_llm.py` menolak:

- host non-loopback (contoh `192.168.1.10`, `10.0.0.5`, `8.8.8.8`);
- hostname `localhost` (untuk menghindari DNS rebinding);
- HTTPS;
- userinfo (`user:pass@`);
- query, fragment, dan path selain `/`, `/v1`, `/v1/`;
- port 0 atau > 65535;
- URL malformed.

Endpoint loopback numerik `127.0.0.1` dan `::1` diterima.

## 3. Prosedur benchmark

Skrip: `workspace/test-tmp/f11_benchmark.py`.

Perintah:

```bash
cd /data/data/com.termux/files/home/agentic-ai-zero
python -B workspace/test-tmp/f11_benchmark.py
```

Parameter server:

```bash
llama-server \
  -m models/qwen2.5-0.5b-instruct-q4_0.gguf \
  --host 127.0.0.1 \
  --port 8080 \
  -c 2048 \
  -t 4 \
  --no-webui
```

Pengamanan:

- port 8080 diperiksa bebas sebelum start;
- server hanya mengikat `127.0.0.1`;
- tidak ada web UI;
- prompt sintetis, tanpa data pengguna;
- server dihentikan di blok `finally`;
- port diverifikasi menolak koneksi setelah stop;
- hasil mentah disimpan di `outputs/f11-local-inference-raw.json`.

## 4. Hasil

| Metrik | Nilai |
|---|---|
| Startup sampai `/health` siap | 12,746 detik |
| Latensi request 1 | 0,867 detik |
| Latensi request 2 | 0,387 detik |
| Latensi request 3 | 0,377 detik |
| Prompt token | 44 |
| Completion token | 9 |
| Total token | 53 |
| Finish reason | `stop` |
| Panjang konten respons | 18 byte |
| RSS setelah start | 691.096 kB |
| RSS setelah request | 696.544 kB |
| VmHWM | 815.112 kB |
| VmSize | 4.005.564 kB |
| RAM tersedia sebelum | 3.176.004 kB |
| RAM tersedia setelah start | 2.858.020 kB |
| RAM tersedia setelah request | 2.853.340 kB |
| Exit code server | 0 |
| Port loopback terbuka saat uji | Ya |
| Port menolak setelah stop | Ya (`connect_ex` = 111) |
| Proses `llama-server` tersisa | Tidak ada |

Interpretasi:

- Model 0,5B Q4_0 dapat dimuat dan melayani chat completion di perangkat.
- RSS server sekitar 691–697 MB; puncak (`VmHWM`) sekitar 815 MB.
- Startup lebih dari 12 detik; latensi inference setelah model siap di bawah
  1 detik untuk prompt pendek.
- Context 2048 cukup untuk benchmark dan menjaga penggunaan RAM.

## 5. Bukti

- `outputs/f11-local-inference-raw.json` — hasil terstruktur.
- `workspace/test-tmp/f11-server-stdout.log` — log server.
- `workspace/test-tmp/f11-server-stderr.log` — log error server.
- `tests/test_local_inference.py` — guard endpoint dan integritas model.
- `tests/test_local_llm.py` — 16 tes provider lokal.

## 6. Batasan

1. Hanya 3 request sintetis; bukan benchmark throughput jangka panjang.
2. Hanya satu model dan satu konfigurasi thread/context.
3. RSS diukur dari `/proc/<pid>/status`; tidak memisahkan shared memory,
   mmap model, dan cache.
4. Tidak ada pengujian pada beberapa perangkat atau versi Android.
5. Tidak ada pengujian concurrent request.
6. Tidak ada soak test; stabilitas jangka panjang belum diukur.
7. Benchmark tidak menguji kualitas jawaban secara luas.

## 7. Kesimpulan

Inference lokal berjalan nyata pada loopback, model terverifikasi, RAM
terukur, dan server berhenti bersih. Status F11.5: **PASS** untuk cakupan
benchmark yang dijalankan, dengan batasan cakupan yang tercatat.
