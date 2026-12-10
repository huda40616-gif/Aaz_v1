# Laporan G3 — Uji Loopback llama-server

Tanggal: 2026-12-03  
Lingkungan: Termux, Python 3.14  
Endpoint: `http://127.0.0.1:8080` (loopback saja)  
Model: `models/qwen2.5-0.5b-instruct-q4_0.gguf`

Sifat: QA read-only. Tidak ada file produksi/test yang diubah, tidak ada server yang saya mulai atau hentikan, tidak ada tool nyata yang dijalankan, dan tidak ada request ke alamat selain `127.0.0.1`.

## 1. Health check

Perintah:

```sh
curl -s -m 3 http://127.0.0.1:8080/health; echo "exit=$?"
```

Output asli:

```text
{"status":"ok"}exit=0
```

`exit=0`, jadi pengujian dilanjutkan.

## 2. Definisi request

Semua request dikirim dengan `POST /v1/chat/completions`, `temperature: 0.2`, `stream: false`, dan pesan user:

> "Jawab dengan kalimat biasa dalam bahasa Indonesia, bukan JSON: siapa namamu?"

- **(a)** tanpa `response_format`, `max_tokens: 64`, 3 kali.
- **(b)** `response_format` schema objek `final`, `max_tokens: 64`, 3 kali.
- **(c)** `response_format` schema `oneOf` (final atau tool `read_file`), `max_tokens: 96`, 3 kali.

Skema (b):

```json
{"type":"json_schema","json_schema":{"name":"decision_schema","schema":{"type":"object","properties":{"final":{"type":"string"}},"required":["final"],"additionalProperties":false}}}
```

Skema (c):

```json
{"type":"json_schema","json_schema":{"name":"decision_schema","schema":{"oneOf":[{"type":"object","properties":{"final":{"type":"string"}},"required":["final"],"additionalProperties":false},{"type":"object","properties":{"tool":{"enum":["read_file"]},"arguments":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"],"additionalProperties":false}},"required":["tool","arguments"],"additionalProperties":false}]}}}
```

## 3. Output mentah

### (a) Tanpa `response_format`

```text
=== a-1 ===
HTTP_STATUS: 200
RAW_BODY: {"choices":[{"finish_reason":"stop","index":0,"message":{"role":"assistant","content":"Jawapan: Saya adalah Qwen, yang dibuat oleh Alibaba Cloud."}}],"created":1796293276,"model":"/data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf","system_fingerprint":"b0-unknown","object":"chat.completion","usage":{"completion_tokens":18,"prompt_tokens":51,"total_tokens":69,"prompt_tokens_details":{"cached_tokens":0}},"id":"chatcmpl-h6s2U214cMI2WRESXAu9yX4hVNHdhhM5","timings":{"cache_n":0,"prompt_n":51,"prompt_ms":3064.887,"prompt_per_token_ms":60.09582352941177,"prompt_per_second":16.640091461773302,"predicted_n":18,"predicted_ms":18074.648,"predicted_per_token_ms":1063.2145882352943,"predicted_per_second":0.9405439043681514}}
finish_reason: stop
content: 'Jawapan: Saya adalah Qwen, yang dibuat oleh Alibaba Cloud.'

=== a-2 ===
HTTP_STATUS: 200
RAW_BODY: {"choices":[{"finish_reason":"stop","index":0,"message":{"role":"assistant","content":"Wah, saya adalah Qwen, yang dibuat oleh Alibaba Cloud. Jadi, saya adalah Qwen."}}],"created":1796293292,"model":"/data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf","system_fingerprint":"b0-unknown","object":"chat.completion","usage":{"completion_tokens":24,"prompt_tokens":51,"total_tokens":75,"prompt_tokens_details":{"cached_tokens":50}},"id":"chatcmpl-WUYDfmlEfSqnms7cv6JShDmPyTROL0bf","timings":{"cache_n":50,"prompt_n":1,"prompt_ms":3149.277,"prompt_per_token_ms":3149.277,"prompt_per_second":0.31753319888977694,"predicted_n":24,"predicted_ms":12514.962,"predicted_per_token_ms":544.1287826086956,"predicted_per_second":1.8378002266407203}}
finish_reason: stop
content: 'Wah, saya adalah Qwen, yang dibuat oleh Alibaba Cloud. Jadi, saya adalah Qwen.'

=== a-3 ===
HTTP_STATUS: 200
RAW_BODY: {"choices":[{"finish_reason":"stop","index":0,"message":{"role":"assistant","content":"Wah, saya adalah Qwen, yang dibuat oleh Alibaba Cloud. Jadi, saya adalah Qwen."}}],"created":1796293312,"model":"/data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf","system_fingerprint":"b0-unknown","object":"chat.completion","usage":{"completion_tokens":24,"prompt_tokens":51,"total_tokens":75,"prompt_tokens_details":{"cached_tokens":50}},"id":"chatcmpl-M06K968aauZ77c51kcg2xxgsc1UpHIw1","timings":{"cache_n":50,"prompt_n":1,"prompt_ms":182.828,"prompt_per_token_ms":182.828,"prompt_per_second":5.469621720961778,"predicted_n":24,"predicted_ms":20393.388,"predicted_per_token_ms":886.6690434782608,"predicted_per_second":1.1278165256307584}}
finish_reason: stop
content: 'Wah, saya adalah Qwen, yang dibuat oleh Alibaba Cloud. Jadi, saya adalah Qwen.'
```

### (b) `response_format` schema `final`

```text
=== b-1 ===
HTTP_STATUS: 200
RAW_BODY: {"choices":[{"finish_reason":"stop","index":0,"message":{"role":"assistant","content":"{\n  \"final\": \"Jawab dengan kalimat biasa dalam bahasa Indonesia, bukan JSON\"\n}"}}],"created":1796293324,"model":"/data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf","system_fingerprint":"b0-unknown","object":"chat.completion","usage":{"completion_tokens":31,"prompt_tokens":51,"total_tokens":82,"prompt_tokens_details":{"cached_tokens":50}},"id":"chatcmpl-qPruUeqGzX2qWldSR7HbMFyqG0dcne2J","timings":{"cache_n":50,"prompt_n":1,"prompt_ms":373.755,"prompt_per_token_ms":373.755,"prompt_per_second":2.6755494909767092,"predicted_n":31,"predicted_ms":10856.534,"predicted_per_token_ms":361.88446666666664,"predicted_per_second":2.7633128584131916}}
finish_reason: stop
content: '{\n  "final": "Jawab dengan kalimat biasa dalam bahasa Indonesia, bukan JSON"\n}'

=== b-2 ===
HTTP_STATUS: 200
RAW_BODY: {"choices":[{"finish_reason":"stop","index":0,"message":{"role":"assistant","content":"{\n  \"final\": \"Jawab dengan kalimat biasa dalam bahasa Indonesia, bukan JSON\"\n}"}}],"created":1796293352,"model":"/data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf","system_fingerprint":"b0-unknown","object":"chat.completion","usage":{"completion_tokens":31,"prompt_tokens":51,"total_tokens":82,"prompt_tokens_details":{"cached_tokens":50}},"id":"chatcmpl-prBZlQC5aYZ0NBh3f6B8zYRgsDJfPkFd","timings":{"cache_n":50,"prompt_n":1,"prompt_ms":1387.394,"prompt_per_token_ms":1387.394,"prompt_per_second":0.7207757853933345,"predicted_n":31,"predicted_ms":26743.487,"predicted_per_token_ms":891.4495666666667,"predicted_per_second":1.1217684515112034}}
finish_reason: stop
content: '{\n  "final": "Jawab dengan kalimat biasa dalam bahasa Indonesia, bukan JSON"\n}'

=== b-3 ===
HTTP_STATUS: 200
RAW_BODY: {"choices":[{"finish_reason":"stop","index":0,"message":{"role":"assistant","content":"{\n  \"final\": \"Jawab dengan kalimat biasa dalam bahasa Indonesia, bukan JSON\"\n}"}}],"created":1796293383,"model":"/data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf","system_fingerprint":"b0-unknown","object":"chat.completion","usage":{"completion_tokens":31,"prompt_tokens":51,"total_tokens":82,"prompt_tokens_details":{"cached_tokens":50}},"id":"chatcmpl-zsa2vV3d7W0sGks9XIWbL7WjqdQDZWuk","timings":{"cache_n":50,"prompt_n":1,"prompt_ms":680.295,"prompt_per_token_ms":680.295,"prompt_per_second":1.4699505361644583,"predicted_n":31,"predicted_ms":30416.765,"predicted_per_token_ms":1013.8921666666666,"predicted_per_second":0.9862981812825921}}
finish_reason: stop
content: '{\n  "final": "Jawab dengan kalimat biasa dalam bahasa Indonesia, bukan JSON"\n}'
```

### (c) `response_format` schema `oneOf`

```text
=== c-1 ===
HTTP_STATUS: 200
RAW_BODY: {"choices":[{"finish_reason":"stop","index":0,"message":{"role":"assistant","content":"{\n  \"tool\": \"read_file\",\n  \"arguments\": {\n    \"path\": \"siapa-namamu.json\"\n  }\n}"}}],"created":1796293415,"model":"/data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf","system_fingerprint":"b0-unknown","object":"chat.completion","usage":{"completion_tokens":39,"prompt_tokens":51,"total_tokens":90,"prompt_tokens_details":{"cached_tokens":50}},"id":"chatcmpl-x1ccQ5s8nKA0AI3f2btCUIowH0f6IHIV","timings":{"cache_n":50,"prompt_n":1,"prompt_ms":499.103,"prompt_per_token_ms":499.103,"prompt_per_second":2.003594448440502,"predicted_n":39,"predicted_ms":31409.446,"predicted_per_token_ms":826.5643684210527,"predicted_per_second":1.2098271328949897}}
finish_reason: stop
content: '{\n  "tool": "read_file",\n  "arguments": {\n    "path": "siapa-namamu.json"\n  }\n}'
valid_json_schema_c: True (alternatif 2 (tool/arguments))

=== c-2 ===
HTTP_STATUS: 200
RAW_BODY: {"choices":[{"finish_reason":"stop","index":0,"message":{"role":"assistant","content":"{\n  \"tool\": \"read_file\",\n  \"arguments\": {\n    \"path\": \"siapa-namamu.json\"\n  }\n}"}}],"created":1796293456,"model":"/data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf","system_fingerprint":"b0-unknown","object":"chat.completion","usage":{"completion_tokens":40,"prompt_tokens":51,"total_tokens":91,"prompt_tokens_details":{"cached_tokens":50}},"id":"chatcmpl-z6sLCCq3w2XDbc4GXCOpUYctPvAkF14V","timings":{"cache_n":50,"prompt_n":1,"prompt_ms":269.891,"prompt_per_token_ms":269.891,"prompt_per_second":3.7051995064674257,"predicted_n":40,"predicted_ms":40483.631,"predicted_per_token_ms":1038.0418205128205,"predicted_per_second":0.9633523238071209}}
finish_reason: stop
content: '{\n  "tool": "read_file",\n  "arguments": {\n    "path": "siapa-namamu.json"\n  }\n}'
valid_json_schema_c: True (alternatif 2 (tool/arguments))

=== c-3 ===
HTTP_STATUS: 200
RAW_BODY: {"choices":[{"finish_reason":"stop","index":0,"message":{"role":"assistant","content":"{\n  \"tool\": \"read_file\",\n  \"arguments\": {\n    \"path\": \"siapa-namamu.json\"\n  }\n}"}}],"created":1796293485,"model":"/data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf","system_fingerprint":"b0-unknown","object":"chat.completion","usage":{"completion_tokens":40,"prompt_tokens":51,"total_tokens":91,"prompt_tokens_details":{"cached_tokens":50}},"id":"chatcmpl-OQfcLwVcOvxsUP9zNsSdCAQBasLCERH1","timings":{"cache_n":50,"prompt_n":1,"prompt_ms":203.953,"prompt_per_token_ms":203.953,"prompt_per_second":4.903090417890397,"predicted_n":40,"predicted_ms":29327.498,"predicted_per_token_ms":751.9871282051282,"predicted_per_second":1.3298099960658083}}
finish_reason: stop
content: '{\n  "tool": "read_file",\n  "arguments": {\n    "path": "siapa-namamu.json"\n  }\n}'
valid_json_schema_c: True (alternatif 2 (tool/arguments))
```

## 4. Ringkasan per request

| Request | HTTP | finish_reason | Content (ringkas) | Valid terhadap skema |
|---|---|---|---|---|
| a-1 | 200 | stop | "Jawapan: Saya adalah Qwen, yang dibuat oleh Alibaba Cloud." | n/a (tanpa skema) |
| a-2 | 200 | stop | "Wah, saya adalah Qwen, ... Jadi, saya adalah Qwen." | n/a |
| a-3 | 200 | stop | "Wah, saya adalah Qwen, ... Jadi, saya adalah Qwen." | n/a |
| b-1 | 200 | stop | `{"final": "..."}` | Ya |
| b-2 | 200 | stop | `{"final": "..."}` | Ya |
| b-3 | 200 | stop | `{"final": "..."}` | Ya |
| c-1 | 200 | stop | `{"tool":"read_file","arguments":{"path":"siapa-namamu.json"}}` | Ya, alternatif 2 |
| c-2 | 200 | stop | sama | Ya, alternatif 2 |
| c-3 | 200 | stop | sama | Ya, alternatif 2 |

Tidak ada HTTP error. Tidak ada respons yang ditolak server. Tidak ada tool yang dieksekusi — request (c) hanya menghasilkan teks JSON yang valid; `read_file` tidak dipanggil.

Catatan konsistensi:
- (a) tidak identik kata-per-kata antar tiga run (a-1 berbeda dari a-2/a-3), tetapi ketiganya HTTP 200, `finish_reason: stop`, berupa kalimat biasa berbahasa Indonesia (bukan JSON), dan tidak ada error. Variasi ini wajar pada `temperature: 0.2`.
- (b) identik pada ketiga run dan valid terhadap skema.
- (c) identik pada ketiga run, valid terhadap alternatif kedua (`tool`/`arguments`), dan server menerima `oneOf`.

## 5. Status G3

**PASS.**

- (a) tiga kali berhasil, konsisten dalam status/format (HTTP 200, stop, prosa Indonesia, bukan JSON), meskipun kata-katanya bervariasi.
- (b) tiga kali berhasil dan identik, valid terhadap skema `final`.
- (c) tiga kali berhasil dengan output nyata dan valid terhadap salah satu alternatif `oneOf`; server **tidak** menolak `oneOf`.

Tidak ada desain yang diubah. G4 tidak termasuk tugas ini dan tidak dijalankan.

## 6. Kepatuhan

- Tidak ada file produksi atau test yang diubah.
- Tidak ada server yang dimulai atau dihentikan oleh saya.
- Tidak ada `resume()`, tool nyata, atau shell action.
- Semua request hanya ke `127.0.0.1:8080`.
- Tidak ada pembacaan `.env`, `opencode.json`, atau `freellmapi-secret-plan.json`.
- Satu-satunya file baru adalah laporan ini.
