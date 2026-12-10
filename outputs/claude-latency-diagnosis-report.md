# Laporan Diagnosis Latensi — Timeout G4

Tanggal: 2026-12-03  
Lingkungan: Termux, Python 3.14  
Proyek: `~/agentic-ai-zero`  
Sifat: QA read-only. Tidak ada file kode, test, konfigurasi, skrip, timeout, atau kontrak provider yang diubah. Tidak ada llama-server yang dimulai, dihentikan, atau dimulai ulang. Tidak ada `resume()`, tool nyata, shell action, git operation, atau request selain `127.0.0.1`. Tidak ada file sensitif atau environment variable yang dibaca secara keseluruhan.

## Langkah 1 — Health dan proses

Perintah:

```sh
curl -s -m 3 http://127.0.0.1:8080/health; echo "exit=$?"
ps -eo pid,pcpu,etime,args | grep -i "[l]lama-server"
```

Output asli:

```text
{"status":"ok"}exit=0
32289 64.4    01:57:37 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
```

`exit=0`, jadi langkah 4 dan 5 dijalankan.

## Langkah 2 — Beban lain saat ini

Perintah:

```sh
ps -eo pid,pcpu,etime,args --sort=-pcpu | head -8
```

Output asli:

```text
  PID %CPU     ELAPSED COMMAND
32289 64.4    01:57:41 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
  495 50.0       00:00 head -8
17973  5.9    04:00:21 /data/data/com.termux/files/usr/bin/bun --smol --no-install --no-env-file --no-warnings --use-system-ca --config=/data/data/com.termux/files/usr/lib/opencode/bunfig.toml --user-agent=opencode/latest/2.3.2/cli /data/data/com.termux/files/usr/lib/opencode/index.js
18019  2.8    04:00:14 /data/data/com.termux/files/usr/bin/bun /data/data/com.termux/files/usr/lib/opencode/index.js serve --service
30625  0.0    02:49:31 /data/data/com.termux/files/usr/bin/bash -l
17870  0.0    04:00:28 /data/data/com.termux/files/usr/bin/bash -l
  493  0.0       00:00 /data/data/com.termux/files/usr/bin/bash -c ps -eo pid,pcpu,etime,args --sort=-pcpu | head -8
```

Catatan: PID 495 (`head -8`, 50.0%) adalah artefak perintah pengukuran itu sendiri dan berumur `00:00`. PID 17973 (5.9%) dan 18019 (2.8%) adalah proses `bun` OpenCode, bukan beban tinggi. Tidak ada proses lain dengan `%CPU` tinggi selain `llama-server` (64.4%) dan artefak `head`. Pengukuran ini dilakukan **sebelum** rerun, bukan selama rerun.

## Langkah 3 — Audit sebelum rerun

Perintah sesuai instruksi:

```sh
wc -l ~/agentic-ai-zero/logs/audit.jsonl; echo "rc=$?"
```

Output asli:

```text
45 /data/data/com.termux/files/home/agentic-ai-zero/logs/audit.jsonl
rc=0
```

Tambahan karena skrip G4 diketahui menulis ke path audit di direktori sementara, saya mencatat baseline file itu juga:

```text
$ wc -l /data/data/com.termux/files/usr/tmp/opencode/g4_audit.jsonl; echo "rc=$?"
9 /data/data/com.termux/files/usr/tmp/opencode/g4_audit.jsonl
rc=0
```

## Langkah 4 — Rerun G4 sekali

Skrip sudah ada:

```text
$ ls -l /data/data/com.termux/files/usr/tmp/opencode/g4_e2e.py; echo "exists_rc=$?"
-rw-------. 1 u0_a235 u0_a235 1382 Dec  3 17:28 /data/data/com.termux/files/usr/tmp/opencode/g4_e2e.py
exists_rc=0
```

Perintah:

```sh
cd ~/agentic-ai-zero && timeout 300 python /data/data/com.termux/files/usr/tmp/opencode/g4_e2e.py; echo "rc=$?"
```

Output asli:

```text
registry_tools: []
provider_type: LocalLLMProvider
provider_module: providers.local_llm

=== run-1 ===
session_id: ec79597d-f9b4-4c3f-abe4-56f83073c396
status: failed
iterations: 1
content: None
error: 'Permintaan AI gagal: ProviderError'
approval_id: None
task_id: None

=== run-2 ===
session_id: 08c3d6dc-f99f-4a3c-92ed-1040c6a8a8b9
status: completed
iterations: 1
content: 'Indonesia adalah sebuah negara yang memiliki sejarah dan budaya yang kuat, serta memiliki sektor ekonomi yang sangat kuat dan berkembang dalam beberapa tahun terakhir.'
error: None
approval_id: None
task_id: None

=== run-3 ===
session_id: b3183293-9a2d-4db5-ac62-a44c8cf7737e
status: completed
iterations: 1
content: 'Indonesia adalah sebuah negara yang memiliki sejarah dan budaya yang kuat dan bersemangat dalam berbagai bidang, termasuk kehidupan budaya, ekonomi, dan politik.'
error: None
approval_id: None
task_id: None

rc=0
```

Waktu mulai/selesai per run tidak dicetak oleh skrip, jadi tidak tersedia dari output skrip. Sumber timing yang tersedia adalah baris audit baru pada Langkah 5 dan baris server log pada Langkah 6.

## Langkah 5 — Audit sesudah rerun

Perintah sesuai instruksi:

```sh
wc -l ~/agentic-ai-zero/logs/audit.jsonl; echo "rc=$?"
tail -n +46 ~/agentic-ai-zero/logs/audit.jsonl
```

Output asli:

```text
45 /data/data/com.termux/files/home/agentic-ai-zero/logs/audit.jsonl
rc=0
```

Tidak ada baris selisih di `logs/audit.jsonl`; jumlahnya tetap 45. Skrip G4 tidak menulis ke file ini melainkan ke path audit sementara. Baris selisih dari file yang benar-benar dipakai skrip:

```text
$ wc -l /data/data/com.termux/files/usr/tmp/opencode/g4_audit.jsonl; echo "rc=$?"
12 /data/data/com.termux/files/usr/tmp/opencode/g4_audit.jsonl
rc=0

$ tail -n +10 /data/data/com.termux/files/usr/tmp/opencode/g4_audit.jsonl
{"timestamp":"2026-12-03T12:17:23.132932+00:00","event":"llm_request_failed","task_id":null,"status":"error","details":{"error_type":"ProviderError"}}
{"timestamp":"2026-12-03T12:17:52.451546+00:00","event":"llm_request_completed","task_id":null,"status":"success","details":{"model":"[REDACTED]","finish_reason":"stop"}}
{"timestamp":"2026-12-03T12:17:57.263746+00:00","event":"llm_request_completed","task_id":null,"status":"success","details":{"model":"[REDACTED]","finish_reason":"stop"}}
```

Field yang diminta: `event` dan `status` untuk tiga entri baru adalah:
1. `llm_request_failed`, `error`
2. `llm_request_completed`, `success`
3. `llm_request_completed`, `success`

## Langkah 6 — Timing dari log llama-server

Perintah:

```sh
tail -n 60 ~/llama-server.log
```

Output asli:

```text
93.46.688.549 I slot       select: id  2 | task -1 | selected slot by LCP similarity, f_sim_best = 1.000 (> 0.100 thold), f_keep = 0.878
93.46.689.291 I slot launch_slot_: id  2 | task 714 | processing task, is_child = 0
93.46.689.328 W slot   operator(): id  2 | task 714 | need to evaluate at least 1 token for each active slot (n_past = 245, task.n_tokens() = 245)
93.46.689.329 W slot   operator(): id  2 | task 714 | n_past was set to 244
93.47.247.423 W srv          stop: cancel task, id_task = 687
93.47.932.682 I slot      release: id  1 | task 687 | stop processing: n_tokens = 270, truncated = 0
94.17.280.511 W srv          stop: cancel task, id_task = 714
94.17.339.387 I slot      release: id  2 | task 714 | stop processing: n_tokens = 260, truncated = 0
94.20.585.475 I slot       select: id  1 | task -1 | selected slot by LCP similarity, f_sim_best = 1.000 (> 0.100 thold), f_keep = 0.907
94.20.586.432 I slot launch_slot_: id  1 | task 733 | processing task, is_child = 0
94.20.589.207 W slot   operator(): id  1 | task 733 | need to evaluate at least 1 token for each active slot (n_past = 245, task.n_tokens() = 245)
94.20.589.244 W slot   operator(): id  1 | task 733 | n_past was set to 244
94.51.590.407 W srv          stop: cancel task, id_task = 733
94.52.665.893 I slot       select: id  3 | task -1 | selected slot by LRU, n_tokens = 0, t_last = 13011524523
94.52.671.796 I slot launch_slot_: id  3 | task 755 | processing task, is_child = 0
94.52.671.874 I slot      release: id  1 | task 733 | stop processing: n_tokens = 265, truncated = 0
94.52.671.948 W slot   operator(): id  3 | task 755 | need to evaluate at least 1 token for each active slot (n_past = 245, task.n_tokens() = 245)
94.52.671.951 W slot   operator(): id  3 | task 755 | n_past was set to 244
95.21.624.720 W srv          stop: cancel task, id_task = 755
95.22.546.288 I slot       select: id  1 | task -1 | selected slot by LCP similarity, f_sim_best = 1.000 (> 0.100 thold), f_keep = 0.925
95.22.546.978 I slot launch_slot_: id  1 | task 775 | processing task, is_child = 0
95.22.547.054 I slot      release: id  3 | task 755 | stop processing: n_tokens = 262, truncated = 0
95.22.547.054 W slot   operator(): id  1 | task 775 | need to evaluate at least 1 token for each active slot (n_past = 245, task.n_tokens() = 245)
95.22.547.054 W slot   operator(): id  1 | task 775 | n_past was set to 244
95.51.660.129 W srv          stop: cancel task, id_task = 775
95.52.285.437 I slot      release: id  1 | task 775 | stop processing: n_tokens = 274, truncated = 0
95.54.881.466 I slot       select: id  0 | task -1 | selected slot by LRU, n_tokens = 0, t_last = 17346289124
95.54.882.457 I slot launch_slot_: id  0 | task 808 | processing task, is_child = 0
95.54.884.345 W slot   operator(): id  0 | task 808 | need to evaluate at least 1 token for each active slot (n_past = 43, task.n_tokens() = 43)
95.54.884.369 W slot   operator(): id  0 | task 808 | n_past was set to 42
96.51.943.027 I slot print_timing: id  0 | task 808 | prompt eval time =     104.88 ms /     1 tokens (  104.88 ms per token,     9.54 tokens per second)
96.51.943.059 I slot print_timing: id  0 | task 808 |        eval time =   56953.79 ms /    48 tokens ( 1211.78 ms per token,     0.83 tokens per second)
96.51.943.061 I slot print_timing: id  0 | task 808 |       total time =   57058.67 ms /    49 tokens
96.51.943.063 I slot print_timing: id  0 | task 808 |    graphs reused =        788
96.51.943.065 I slot print_timing: id  0 | task 808 |   graph reallocs =          0      /     0        (same size) / (changed size)
96.51.943.141 I slot      release: id  0 | task 808 | stop processing: n_tokens = 90, truncated = 0
117.52.924.215 I slot       select: id  2 | task -1 | selected slot by LRU, n_tokens = 0, t_last = 17625833822
117.52.933.604 I slot launch_slot_: id  2 | task 857 | processing task, is_child = 0
117.52.937.429 W slot   operator(): id  2 | task 857 | need to evaluate at least 1 token for each active slot (n_past = 245, task.n_tokens() = 245)
117.52.937.600 W slot   operator(): id  2 | task 857 | n_past was set to 244
118.23.937.936 W srv          stop: cancel task, id_task = 857
118.25.727.365 I slot       select: id  3 | task -1 | selected slot by LRU, n_tokens = 0, t_last = 17691041369
118.25.728.940 I slot launch_slot_: id  3 | task 951 | processing task, is_child = 0
118.25.729.287 W slot   operator(): id  3 | task 951 | need to evaluate at least 1 token for each active slot (n_past = 245, task.n_tokens() = 245)
118.25.729.287 W slot   operator(): id  3 | task 951 | n_past was set to 244
118.52.258.610 I slot print_timing: id  3 | task 951 | prompt eval time =    7119.38 ms /   245 tokens (   29.06 ms per token,    34.41 tokens per second)
118.52.258.673 I slot print_timing: id  3 | task 951 |        eval time =   19409.67 ms /    46 tokens (  431.33 ms per token,     2.32 tokens per second)
118.52.258.676 I slot print_timing: id  3 | task 951 |       total time =   26529.05 ms /   291 tokens
118.52.258.678 I slot print_timing: id  3 | task 951 |    graphs reused =        922
118.52.258.680 I slot print_timing: id  3 | task 951 |   graph reallocs =          0      /     0        (same size) / (changed size)
118.52.259.364 I slot      release: id  3 | task 951 | stop processing: n_tokens = 290, truncated = 0
118.52.273.201 I slot       select: id  2 | task -1 | selected slot by LCP similarity, f_sim_best = 1.000 (> 0.100 thold), f_keep = 0.727
118.52.274.035 I slot launch_slot_: id  2 | task 999 | processing task, is_child = 0
118.52.275.989 W slot   operator(): id  2 | task 999 | need to evaluate at least 1 token for each active slot (n_past = 245, task.n_tokens() = 245)
118.52.276.247 W slot   operator(): id  2 | task 999 | n_past was set to 244
118.57.072.631 I slot print_timing: id  2 | task 999 | prompt eval time =     171.49 ms /     1 tokens (  171.49 ms per token,     5.83 tokens per second)
118.57.072.705 I slot print_timing: id  2 | task 999 |        eval time =    4625.12 ms /    53 tokens (   88.94 ms per token,    11.24 tokens per second)
118.57.072.737 I slot print_timing: id  2 | task 999 |       total time =    4796.61 ms /    54 tokens
118.57.072.836 I slot print_timing: id  2 | task 999 |    graphs reused =        973
118.57.072.867 I slot print_timing: id  2 | task 999 |   graph reallocs =          0      /     0        (same size) / (changed size)
118.57.073.101 I slot      release: id  2 | task 999 | stop processing: n_tokens = 297, truncated = 0
```

Baris yang relevan untuk rerun ini: task 857 (launch `117.52.933.604`, cancel `118.23.937.936`), task 951 (`total time = 26529.05 ms`), dan task 999 (`total time = 4796.61 ms`). Baris task 808 (`eval time = 56953.79 ms`) berasal dari sesi sebelumnya, bukan dari rerun ini.

## Langkah 7 — Satu request kontrol

Perintah:

```sh
curl -s -m 90 http://127.0.0.1:8080/v1/chat/completions -H "Content-Type: application/json" -d '{"messages":[{"role":"user","content":"Sebutkan satu fakta tentang Indonesia dalam satu kalimat."}],"temperature":0.2,"max_tokens":64,"stream":false}' | grep -o '"timings":{[^}]*}'; echo "rc=$?"
```

Output asli:

```text
"timings":{"cache_n":42,"prompt_n":1,"prompt_ms":109.223,"prompt_per_token_ms":109.223,"prompt_per_second":9.15558078426705,"predicted_n":27,"predicted_ms":1396.299,"predicted_per_token_ms":53.70380769230769,"predicted_per_second":18.620653599264912}
rc=0
```

## Tabel timing

| Sumber | Run / request | Status | Nilai asli |
|---|---|---|---|
| Audit temp + server log | run-1 | failed | audit `12:17:23.132932`, `llm_request_failed`, `error`; server `task 857` launch `117.52.933.604` → cancel `118.23.937.936` (selisih 31.004332 s) |
| Audit temp + server log | run-2 | completed | audit `12:17:52.451546`, `llm_request_completed`, `success`; server `task 951` `prompt eval time = 7119.38 ms`, `eval time = 19409.67 ms`, `total time = 26529.05 ms` |
| Audit temp + server log | run-3 | completed | audit `12:17:57.263746`, `llm_request_completed`, `success`; server `task 999` `prompt eval time = 171.49 ms`, `eval time = 4625.12 ms`, `total time = 4796.61 ms` |
| Langkah 7 | request kontrol | `rc=0` | `prompt_ms=109.223`, `predicted_ms=1396.299`, `predicted_n=27` |
| Langkah 6 (historis, bukan rerun) | task 808 | selesai | `eval time = 56953.79 ms`, `total time = 57058.67 ms` |

## Status G4 rerun ini

**FAIL.**

Bukti: run-1 `status: failed`, `content: None`, `error: 'Permintaan AI gagal: ProviderError'`. Pesan asli dari diagnostik traceback pada sesi sebelumnya adalah `ProviderError: Request ke llama-server timeout.`, tetapi pada sesi ini skrip hanya mencetak nama tipe. Dua run berikutnya `completed` dengan content non-kosong, namun aturan menyatakan FAIL jika ada run failed. `rc=0` tidak dipakai sebagai PASS.

## Kesimpulan

**Tidak terbukti** bahwa timeout G4 disebabkan latensi model, berdasarkan kriteria yang ditetapkan.

Alasan:

1. Satu run G4 memang melewati 30000 ms: `task 857` berjalan dari `117.52.933.604` sampai `118.23.937.936` (31.004332 s) sebelum dibatalkan. Ini memenuhi separuh pertama kriteria.
2. Namun timings Langkah 7 menunjukkan `predicted_ms=1396.299`, jauh lebih kecil dan tidak serupa dengan 31 s maupun 26.5 s. Kriteria mensyaratkan angka serupa; tidak terpenuhi.
3. Satu sampel kontrol tidak cukup untuk membuktikan penyebab. Dua run G4 yang berhasil memiliki latency sangat berbeda: `26529.05 ms` dan `4796.61 ms`.
4. Baris log `task 808` dengan `eval time = 56953.79 ms` memang menunjukkan model pernah sangat lambat, tetapi itu berasal dari sesi sebelumnya dan bukan request kontrol sesi ini.
5. Saya tidak mengukur CPU **selama** rerun; pengukuran Langkah 2 hanya sebelum rerun. Karena itu faktor beban lain belum dikontrol.

Dengan demikian data mendukung adanya variasi latensi besar, tetapi tidak cukup untuk menyatakan latensi sebagai penyebab timeout. Saya tidak menyimpulkan stabilitas hanya karena dua run berhasil.

## Pertanyaan keputusan untuk owner

1. Apakah boleh mengubah `timeout_seconds` jika latensi terbukti? Saya tidak mengubahnya.
2. Apakah boleh mengulang request kontrol lebih dari satu kali agar kriteria "satu sampel tidak cukup" terpenuhi?
3. Apakah boleh menambah pencatatan waktu mulai/selesai per run ke skrip G4? Saya tidak mengubah skrip.
4. Apakah perlu pengukuran CPU selama rerun agar faktor beban lain dapat dikontrol?
5. Apakah kebijakan dua test `resume()` tetap NOT_RUN, atau akan ada izin/perubahan terpisah?

## Risiko tersisa

- Waktu mulai/selesai per run tidak dicetak skrip; timing diperoleh dari audit dan log server, bukan dari output G4 langsung.
- `logs/audit.jsonl` tidak berubah selama rerun; skrip menulis ke audit di direktori sementara.
- Satu sampel kontrol dengan `predicted_ms=1396.299` tidak mewakili variasi latensi yang terlihat pada rerun.
- Proses `bun` OpenCode memiliki CPU 5.9% dan 2.8% sebelum rerun, tetapi tidak diukur selama rerun.
- Satu run tetap failed meskipun dua run completed; G4 belum stabil.
- Tidak ada perbaikan, fallback, pelonggaran parser, atau perubahan konfigurasi yang saya lakukan.
