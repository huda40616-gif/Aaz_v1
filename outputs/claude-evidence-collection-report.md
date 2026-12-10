# Laporan Pengumpulan Bukti — Agentic AI Zero

Tanggal: 2026-12-03  
Lingkungan: Termux, Python 3.14  
Proyek: `~/agentic-ai-zero`  
Sifat: QA read-only. Tidak ada file produksi atau test yang diubah; tidak ada llama-server yang dimulai atau dihentikan; tidak ada `resume()`; tidak ada request selain `127.0.0.1`.

## Langkah 1 — Health server dan proses

Perintah:

```sh
curl -s -m 3 http://127.0.0.1:8080/health; echo "exit=$?"
pgrep -fa llama-server; echo "rc=$?"
```

Output asli:

```text
{"status":"ok"}exit=0
6247 /data/data/com.termux/files/usr/bin/bash -c curl -s -m 3 http://127.0.0.1:8080/health; echo "exit=$?"; pgrep -fa llama-server; echo "rc=$?"
32289 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
rc=0
```

Catatan: PID 6247 adalah proses shell tempat perintah ini dijalankan; `pgrep` ikut mencocokkan karena baris perintahnya memuat teks `llama-server`. PID 32289 adalah proses server aktif yang terikat ke `127.0.0.1:8080`.

## Langkah 2 — Suite penuh tanpa dua test `resume()`

Perintah:

```sh
cd ~/agentic-ai-zero && timeout 300 python -m pytest tests/ -q --deselect tests/test_agent_loop.py::AgentLoopTests::test_approved_write_executes_then_completes --deselect tests/test_agent_loop.py::AgentLoopTests::test_wrong_approval_id_does_not_execute 2>&1 | tail -30; echo "pytest_rc=${PIPESTATUS[0]}"
```

Output asli:

```text
........................................................................ [ 15%]
........................................................................ [ 30%]
.................................................................. [ 45%]
............................................... [ 55%]
........................................................................ [ 70%]
........................................................................ [ 86%]
................................................................         [100%]
465 passed, 2 deselected, 31 subtests passed in 7.76s
pytest_rc=0
```

Tidak ada `FAILED`, `ERROR`, atau traceback pada output. Dua test yang dideselect adalah dua test yang memanggil `AgentLoop.resume()`.

## Langkah 3 — Audit log

Perintah pertama:

```sh
grep -c "llm_request_completed" ~/agentic-ai-zero/data/*.jsonl 2>/dev/null; echo "rc=$?"
grep -c "llm_request_failed" ~/agentic-ai-zero/data/*.jsonl 2>/dev/null; echo "rc=$?"
```

Output asli:

```text
rc=2
rc=2
```

Tidak ada file `*.jsonl` di `data/`, sehingga `grep` menghasilkan `rc=2`. Sesuai instruksi, saya mencari path lain.

Perintah:

```sh
find ~/agentic-ai-zero -name "*.jsonl" -not -path "*/.git/*" 2>/dev/null
```

Output asli:

```text
/data/data/com.termux/files/home/agentic-ai-zero/logs/audit.jsonl
/data/data/com.termux/files/home/agentic-ai-zero/router/routing_decisions.jsonl
```

Perintah hitungan hanya pada audit log yang ditemukan:

```sh
grep -c "llm_request_completed" ~/agentic-ai-zero/logs/audit.jsonl; echo "rc=$?"
grep -c "llm_request_failed" ~/agentic-ai-zero/logs/audit.jsonl; echo "rc=$?"
```

Output asli:

```text
31
rc=0
2
rc=0
```

Jadi `logs/audit.jsonl` memuat 31 entri `llm_request_completed` dan 2 entri `llm_request_failed`. File `router/routing_decisions.jsonl` tidak dihitung karena bukan audit event yang diminta.

## Langkah 4 — Timings satu request

Perintah:

```sh
curl -s -m 60 http://127.0.0.1:8080/v1/chat/completions -H "Content-Type: application/json" -d '{"messages":[{"role":"user","content":"Sebutkan satu fakta tentang Indonesia dalam satu kalimat."}],"temperature":0.2,"max_tokens":64,"stream":false}' | grep -o '"timings":{[^}]*}'; echo "rc=$?"
```

Output asli:

```text
"timings":{"cache_n":24,"prompt_n":19,"prompt_ms":4542.872,"prompt_per_token_ms":239.09852631578948,"prompt_per_second":4.182376258895254,"predicted_n":40,"predicted_ms":25486.409,"predicted_per_token_ms":653.4976666666666,"predicted_per_second":1.530227345876777}
rc=0
```

Satu request berhasil dengan `predicted_ms` 25486.409 ms untuk 40 token, dan `rc=0`.

## Status gate (satu kalimat per gate, hanya dari output di atas)

| Gate | Status | Kalimat status |
|---|---|---|
| G1 | **NOT_RUN** | Tidak ada perintah audit kode atau dokumen pada Langkah 1–4, jadi G1 tidak dinilai dari bukti pengumpulan ini. |
| G2 | **PARSIAL** | Suite menghasilkan `465 passed, 2 deselected, 31 subtests passed, pytest_rc=0`, tetapi dua test `resume()` sengaja tidak dijalankan sehingga cakupannya tidak penuh. |
| G3 | **PARSIAL** | Health `exit=0`, proses `llama-server` PID 32289 terlihat, dan satu request timing `rc=0`, tetapi uji konsistensi 3× untuk skema tidak dijalankan pada pengumpulan ini. |
| G4 | **NOT_RUN** | Tidak ada tiga run `AgentLoop.start()` baru dengan content non-kosong yang dijalankan di sini, sehingga G4 tidak boleh dinyatakan PASS. |
| G5 | **NOT_RUN** | Tidak ada perintah regresi keamanan terarah pada Langkah 1–4; ringkasan suite tidak menunjukkan nama test keamanan secara eksplisit. |
| G6 | **PASS** | Laporan baru ini berisi output mentah Langkah 1–4 dan dibuat tanpa menimpa laporan lain. |

## Kepatuhan

- Tidak ada file di `agents/`, `runtime/`, `providers/`, `security/`, `router/`, atau `tests/` yang diubah.
- Tidak ada `resume()` yang dijalankan; dua test terkait sengaja dideselect.
- Tidak ada llama-server yang dimulai atau dihentikan; server sudah berjalan berdasarkan `pgrep`.
- Tidak ada request ke alamat selain `127.0.0.1:8080`.
- Tidak ada `git add`, `commit`, `reset`, `checkout`, atau `stash`.
- Tidak ada pembacaan `.env`, `opencode.json`, atau `freellmapi-secret-plan.json`.
- Satu-satunya file baru di dalam proyek adalah laporan ini.
