# Laporan Uji Cold Start dan Korelasi Panas dengan Kegagalan G4

Tanggal: 2026-12-03 (WIB, UTC+7). Lingkup: `~/agentic-ai-zero`, Termux/Android ARM64.

## 1. Batasan pelaksanaan

- QA read-only terhadap proyek. Satu-satunya file proyek yang ditulis adalah laporan ini.
- Tidak mengubah kode, test, konfigurasi, skrip, timeout, atau `AAZ_TIMEOUT_SECONDS`.
- File sampling hanya ditulis di `/data/data/com.termux/files/usr/tmp/opencode/`:
  - `sampler.sh`,
  - `sampling_cold.log` (1.593 baris, 27 blok),
  - `sampling_cold_summary.tsv` (turunan read-only, 27 baris).
- Tidak memulai, menghentikan, atau memulai ulang `llama-server`; PID `32289` tetap berjalan.
- Tidak menghentikan proses apa pun selain sampler yang dibuat sendiri (`30221`).
- Tidak menjalankan `AgentLoop.resume()`, tool nyata, atau shell action selain perintah pengamatan pada tugas ini.
- Tidak ada request jaringan selain loopback `127.0.0.1:8080`.
- Tidak membaca `.env`, `opencode.json`, `freellmapi-secret-plan.json`, atau environment variable secara keseluruhan.
- Tidak menjalankan `git add/commit/reset/checkout/stash`.
- G4 dijalankan **satu kali** pada sesi ini.
- Tidak menimpa laporan lama; laporan target belum ada sebelum ditulis.
- Efek samping runtime: skrip G4 menambah 3 entri ke `g4_audit.jsonl` di direktori tmp, dan `llama-server.log` bertambah karena aktivitas server.

## 2. Ringkasan eksekutif

- Health check loopback berhasil: `{"status":"ok"}exit=0`.
- Jeda pendinginan berlangsung **22:24:11 → 22:34:11** (600 detik). Log server tidak menunjukkan task antara task `2012` (berakhir sekitar 22:17:21) dan task `2062` (mulai sekitar 22:35:01), sehingga tidak ada inferensi server selama jeda.
- Kondisi awal langkah 3 (22:34:25): zona 10 = **50,0 °C**, maksimum 8 zona yang dibaca = **50,4 °C** (zona 13), pcpu `llama-server` = **39,6**.
- Secara kriteria, langkah 3 **lebih rendah** daripada 53,5 °C dari sesi sebelumnya. Namun kondisi dingin **tidak bertahan** sampai run-1 dimulai:
  - 22:35:00 (sebelum G4): zona 10 = **53,1 °C**, maksimum zona CPU = **54,6 °C** (zona 16).
  - 22:35:03 (awal run-1): zona 10 = **57,0 °C**, maksimum zona CPU = **58,5 °C** (zona 16).
- G4 berlangsung **22:35:01 → 22:36:32**: **3 dari 3 run `failed`** (`ProviderError`). Tidak ada run `completed`.
- Task server sesi ini: `2062`, `2100`, `2127`; semuanya `cancel task` setelah sekitar **31,0 / 30,8 / 30,5 detik**. Tidak ada `total time`.
- Suhu maksimum 4 zona (0,1,10,11) per run: **58,9 / 60,5 / 62,8 °C**. Suhu maksimum zona CPU per run: **59,3 / 61,2 / 63,2 °C**. pcpu maksimum `ps`: **40,4 / 41,1 / 42,0**.
- Nilai maksimum seluruh zona selalu **130.048** (zona 21, `usb-conn-therm`) dan kadang zona 51 = **83.000**; keduanya **outlier/tipe tidak dibaca** dan tidak dipakai untuk menyimpulkan suhu CPU.
- **Kesimpulan panas vs kegagalan: belum cukup bukti.** Run-1 yang paling dingin dalam sesi ini juga gagal; tidak ada run berhasil sebagai pembanding; kondisi dingin hilang sebelum run-1; dan semua run berakhir sekitar 30 detik sehingga faktor batas waktu tidak dapat dipisahkan.
- G4 **tidak lulus** pada sesi ini (0 completed, 3 failed). Laporan ini tidak menyatakan PASS.

## 3. Output mentah per langkah

### 3.1 Langkah 1 — health awal

Perintah:

```bash
curl -s -m 3 http://127.0.0.1:8080/health; echo "exit=$?"
```

Output mentah (termasuk pemeriksaan awal):

```text
CEK_AWAL 22:24:01
{"status":"ok"}exit=0
SETELAH_HEALTH 22:24:01
ls: cannot access 'outputs/claude-cold-start-report.md': No such file or directory
rc=2
rc=0
  PID     ELAPSED COMMAND
32289    05:05:01 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
```

Karena `exit=0`, langkah berikutnya dijalankan.

### 3.2 Langkah 2 — jeda pendinginan 10 menit

Perintah latar belakang yang dijalankan:

```bash
date '+COOLDOWN_MULAI %T'
sleep 600
date '+COOLDOWN_SELESAI %T'
```

Output mentah:

```text
COOLDOWN_MULAI 22:24:11
COOLDOWN_SELESAI 22:34:11
```

Durasi: **600 detik**. Tidak ada request ke `llama-server` dari sesi ini selama jeda.

Bukti tidak ada task server selama jeda (dari log langkah 7): task terakhir sebelum jeda adalah `2012` dengan `cancel` pada `298.22.595.011` (sekitar 22:17:21), dan task pertama sesudah jeda adalah `2062` dengan `launch` pada `316.01.910.170` (sekitar 22:35:01). Tidak ada baris task di antara keduanya.

### 3.3 Langkah 3 — kondisi awal sesudah jeda

Perintah:

```bash
date +%T
for z in /sys/class/thermal/thermal_zone*/temp; do echo "$z $(cat $z 2>/dev/null)"; done 2>/dev/null | head -8
ps -eo pid,pcpu,rss,args --sort=-pcpu | head -4
```

Output mentah:

```text
22:34:25
/sys/class/thermal/thermal_zone0/temp 32303
/sys/class/thermal/thermal_zone1/temp 33186
/sys/class/thermal/thermal_zone10/temp 50000
/sys/class/thermal/thermal_zone11/temp 38541
/sys/class/thermal/thermal_zone12/temp 47700
/sys/class/thermal/thermal_zone13/temp 50400
/sys/class/thermal/thermal_zone14/temp 34117
/sys/class/thermal/thermal_zone15/temp 48400
  PID %CPU   RSS COMMAND
32289 39.6 368224 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
30189 33.3  3220 ps -eo pid,pcpu,rss,args --sort=-pcpu
17973  5.6 220880 /data/data/com.termux/files/usr/bin/bun --smol --no-install --no-env-file --no-warnings --use-system-ca --config=/data/data/com.termux/files/usr/lib/opencode/bunfig.toml --user-agent=opencode/latest/2.3.2/cli /data/data/com.termux/files/usr/lib/opencode/index.js
```

Catatan: perintah ini hanya menampilkan **8 baris pertama** zona thermal. Zona CPU `thermal_zone16` tidak termasuk, sehingga nilai “maksimum 8 zona” di langkah ini bukan maksimum seluruh zona CPU.

### 3.4 Langkah 4 — sampler terpisah

Isi `sampler.sh` yang ditulis di direktori tmp:

```sh
#!/bin/sh
OUT=/data/data/com.termux/files/usr/tmp/opencode/sampling_cold.log
: > "$OUT"
while true; do
  {
    echo "--- $(date +%T)"
    ps -eo pid,pcpu,rss,args --sort=-pcpu | head -5
    for z in /sys/class/thermal/thermal_zone*/temp; do
      v=$(cat "$z" 2>/dev/null) || continue
      echo "$z $v"
    done
  } >> "$OUT"
  sleep 2
done
```

Perintah menjalankan sampler:

```bash
sh /data/data/com.termux/files/usr/tmp/opencode/sampler.sh > /dev/null 2>&1 &
echo "sampler_pid=$!"
```

Output mentah:

```text
sampler_pid=30221
```

Verifikasi sampler dan blok pertama:

```text
  PID     ELAPSED COMMAND
30221       00:15 sh /data/data/com.termux/files/usr/tmp/opencode/sampler.sh
rc=0
SAMPLING_AWAL:
--- 22:34:41
  PID %CPU   RSS COMMAND
30224  100  3220 ps -eo pid,pcpu,rss,args --sort=-pcpu
30225  100  3604 head -5
32289 39.6 368224 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
17973  5.6 229324 /data/data/com.termux/files/usr/bin/bun --smol --no-install --no-env-file --no-warnings --use-system-ca --config=/data/data/com.termux/files/usr/lib/opencode/bunfig.toml --user-agent=opencode/latest/2.3.2/cli /data/data/com.termux/files/usr/lib/opencode/index.js
/sys/class/thermal/thermal_zone0/temp 32450
/sys/class/thermal/thermal_zone1/temp 33284
/sys/class/thermal/thermal_zone10/temp 50000
/sys/class/thermal/thermal_zone11/temp 39322
/sys/class/thermal/thermal_zone12/temp 49200
/sys/class/thermal/thermal_zone13/temp 51200
/sys/class/thermal/thermal_zone14/temp 34362
/sys/class/thermal/thermal_zone15/temp 49600
```

Catatan: skrip memakai `sleep 2`, tetapi setiap siklus juga menjalankan `ps` dan membaca seluruh zona thermal. Interval efektif yang teramati adalah sekitar **3–5 detik**, bukan tepat 2 detik.

### 3.5 Langkah 5 — G4 satu kali

Perintah:

```bash
echo "G4_MULAI:"; date +%T
cd ~/agentic-ai-zero && timeout 300 python /data/data/com.termux/files/usr/tmp/opencode/g4_e2e.py; echo "rc=$?"
echo "G4_SELESAI:"; date +%T
```

Output mentah:

```text
G4_MULAI:
22:35:01
registry_tools: []
provider_type: LocalLLMProvider
provider_module: providers.local_llm

=== run-1 ===
session_id: 6c900772-3bef-4e0a-ae36-3a3f30bb0eea
status: failed
iterations: 1
content: None
error: 'Permintaan AI gagal: ProviderError'
approval_id: None
task_id: None

=== run-2 ===
session_id: fe51c9a0-41f4-459d-b01f-e392a88e225a
status: failed
iterations: 1
content: None
error: 'Permintaan AI gagal: ProviderError'
approval_id: None
task_id: None

=== run-3 ===
session_id: 8c682fb7-832a-419b-a8bc-7669061013f1
status: failed
iterations: 1
content: None
error: 'Permintaan AI gagal: ProviderError'
approval_id: None
task_id: None

rc=0
G4_SELESAI:
22:36:32
```

Fakta:

- `rc=0` adalah exit code skrip, bukan status G4.
- Status G4 sesi ini: **0 completed, 3 failed**.
- Skrip berjalan **22:35:01 → 22:36:32** (sekitar 91 detik).

Timestamp audit tiga run (UTC, dari `g4_audit.jsonl`):

```text
{"timestamp":"2026-12-03T15:35:32.120053+00:00","event":"llm_request_failed","task_id":null,"status":"error","details":{"error_type":"ProviderError"}}
{"timestamp":"2026-12-03T15:36:02.152283+00:00","event":"llm_request_failed","task_id":null,"status":"error","details":{"error_type":"ProviderError"}}
{"timestamp":"2026-12-03T15:36:32.188307+00:00","event":"llm_request_failed","task_id":null,"status":"error","details":{"error_type":"ProviderError"}}
```

Timestamp tersebut sama dengan **22:35:32.120**, **22:36:02.152**, dan **22:36:32.188** WIB. Karena skrip mulai 22:35:01, batas run yang dipakai adalah:

| Run | Mulai (perkiraan) | Selesai (audit) |
|---|---|---|
| run-1 | `22:35:01` | `22:35:32.120` |
| run-2 | `22:35:32.120` | `22:36:02.152` |
| run-3 | `22:36:02.152` | `22:36:32.188` |

Waktu mulai run-2 dan run-3 adalah batas antar-timestamp audit, bukan timestamp eksplisit dari skrip.

### 3.6 Langkah 6 — hentikan hanya sampler 30221

Perintah:

```bash
kill 30221; echo "rc=$?"
```

Output mentah:

```text
rc=0
  PID COMMAND
rc=1
```

`rc=1` pada `ps -p 30221` berarti sampler sudah tidak ada.

### 3.7 Langkah 7 — timing server

Perintah:

```bash
grep -E "task [0-9]+|total time|cancel" ~/llama-server.log | tail -n 30
```

Output mentah:

```text
296.51.502.886 I slot launch_slot_: id  0 | task 1942 | processing task, is_child = 0
296.51.507.837 W slot   operator(): id  0 | task 1942 | need to evaluate at least 1 token for each active slot (n_past = 245, task.n_tokens() = 245)
296.51.507.889 W slot   operator(): id  0 | task 1942 | n_past was set to 244
297.22.521.165 W srv          stop: cancel task, id_task = 1942
297.23.909.756 I slot launch_slot_: id  3 | task 1978 | processing task, is_child = 0
297.23.909.784 I slot      release: id  0 | task 1942 | stop processing: n_tokens = 279, truncated = 0
297.23.909.817 W slot   operator(): id  3 | task 1978 | need to evaluate at least 1 token for each active slot (n_past = 245, task.n_tokens() = 245)
297.23.909.819 W slot   operator(): id  3 | task 1978 | n_past was set to 244
297.52.554.426 W srv          stop: cancel task, id_task = 1978
297.53.178.851 I slot launch_slot_: id  0 | task 2012 | processing task, is_child = 0
297.53.179.114 I slot      release: id  3 | task 1978 | stop processing: n_tokens = 276, truncated = 0
297.53.179.274 W slot   operator(): id  0 | task 2012 | need to evaluate at least 1 token for each active slot (n_past = 245, task.n_tokens() = 245)
297.53.179.409 W slot   operator(): id  0 | task 2012 | n_past was set to 244
298.22.595.011 W srv          stop: cancel task, id_task = 2012
298.22.976.958 I slot      release: id  0 | task 2012 | stop processing: n_tokens = 291, truncated = 0
316.01.910.170 I slot launch_slot_: id  0 | task 2062 | processing task, is_child = 0
316.01.917.726 W slot   operator(): id  0 | task 2062 | need to evaluate at least 1 token for each active slot (n_past = 245, task.n_tokens() = 245)
316.01.918.043 W slot   operator(): id  0 | task 2062 | n_past was set to 244
316.32.107.134 I slot launch_slot_: id  2 | task 2100 | processing task, is_child = 0
316.32.107.209 W slot   operator(): id  2 | task 2100 | need to evaluate at least 1 token for each active slot (n_past = 245, task.n_tokens() = 245)
316.32.107.212 W slot   operator(): id  2 | task 2100 | n_past was set to 244
316.32.913.012 W srv          stop: cancel task, id_task = 2062
316.34.671.995 I slot      release: id  0 | task 2062 | stop processing: n_tokens = 282, truncated = 0
317.02.523.276 I slot launch_slot_: id  0 | task 2127 | processing task, is_child = 0
317.02.523.319 W slot   operator(): id  0 | task 2127 | need to evaluate at least 1 token for each active slot (n_past = 245, task.n_tokens() = 245)
317.02.523.343 W slot   operator(): id  0 | task 2127 | n_past was set to 244
317.02.940.611 W srv          stop: cancel task, id_task = 2100
317.04.627.978 I slot      release: id  2 | task 2100 | stop processing: n_tokens = 270, truncated = 0
317.32.975.663 W srv          stop: cancel task, id_task = 2127
317.33.961.683 I slot      release: id  0 | task 2127 | stop processing: n_tokens = 261, truncated = 0
```

Pemetaan task ke run:

| Run | Task | Launch | Cancel | Durasi launch→cancel | `total time` |
|---|---|---:|---:|---:|---|
| run-1 | 2062 | `316.01.910.170` | `316.32.913.012` | ~31,003 detik | tidak ada (cancelled) |
| run-2 | 2100 | `316.32.107.134` | `317.02.940.611` | ~30,833 detik | tidak ada (cancelled) |
| run-3 | 2127 | `317.02.523.276` | `317.32.975.663` | ~30,452 detik | tidak ada (cancelled) |

Task `1942`, `1978`, dan `2012` berasal dari sesi sebelumnya dan hanya muncul karena `tail -n 30` mencakupnya. Task tersebut bukan bagian dari G4 sesi ini. Tidak ada task antara `2012` dan `2062`, sehingga tidak ada inferensi server selama jeda 22:24:11–22:34:11.

### 3.8 Langkah 8 — korelasi sampling

Statistik berkas:

```text
SAMPLING:
1593 /data/data/com.termux/files/usr/tmp/opencode/sampling_cold.log
27 blok
```

#### 3.8.1 Ringkasan per blok (turunan dari sampling_cold.log)

Kolom: `waktu`, `pcpu llama`, `m4` (maks zona 0,1,10,11), `m8` (maks zona 0,1,10,11,12,13,14,15), `mcpu` (maks zona 10,12,13,15,16,17), `mall` (maks semua zona), lalu zona pemicu masing-masing.

```text
22:34:41	39.6	50000	51200	52700	130048	10	13	16	21
22:34:44	39.5	49600	49600	51900	130048	10	10	16	21
22:34:47	39.5	50000	50800	52700	130048	10	13	16	21
22:34:50	39.5	49600	51200	52700	130048	10	13	16	21
22:34:53	39.5	51200	52300	53900	130048	10	13	16	21
22:34:56	39.5	53100	53100	53500	130048	10	10	16	21
22:35:00	39.5	53100	53900	54600	130048	10	13	16	21
22:35:03	39.5	57000	57000	58500	130048	10	10	16	21
22:35:08	39.7	56600	57400	58100	130048	10	13	16	21
22:35:12	39.8	57400	58100	58100	130048	10	13	13	21
22:35:17	39.9	58900	58900	58900	130048	10	10	10	21
22:35:22	40.1	57700	58900	59300	130048	10	13	16	21
22:35:27	40.2	58100	58100	58100	130048	10	10	10	21
22:35:31	40.4	58500	58500	58500	130048	10	10	10	21
22:35:36	40.5	59300	59300	60100	130048	10	10	16	21
22:35:41	40.6	59700	60100	60100	130048	10	13	13	21
22:35:45	40.7	59700	59700	60500	130048	10	10	16	21
22:35:50	40.9	58900	59300	59700	130048	10	13	16	21
22:35:55	41.0	60500	60500	61200	130048	10	10	16	21
22:35:59	41.1	60500	60500	60500	130048	10	10	10	21
22:36:05	41.3	61200	61200	61200	130048	10	10	10	21
22:36:10	41.4	61200	61200	62400	130048	10	10	16	21
22:36:16	41.5	61200	61200	61600	130048	10	10	16	21
22:36:21	41.7	62000	62000	62400	130048	10	10	16	21
22:36:26	41.8	62800	62800	62800	130048	10	10	10	21
22:36:32	42.0	62800	62800	63200	130048	10	10	16	21
22:36:36	42.0	58100	59300	59300	130048	10	13	13	21
```

Catatan: nilai suhu dalam **millidegree** (mis. `62800` = 62,8 °C dengan konvensi sysfs). `mall` selalu `130048` dari zona 21; nilai itu bukan suhu CPU.

#### 3.8.2 Agregasi per jendela

Perintah agregasi memakai batas:

- pra: `22:34:41–22:35:00`
- run-1: `22:35:01–22:35:32`
- run-2: `22:35:33–22:36:02`
- run-3: `22:36:03–22:36:32`
- pasca: sesudah `22:36:32`

Output mentah:

```text
window   n pcpu_max    m4_max    m8_max  mcpu_max  mall_max
pra      7     39.6     53100     53900     54600    130048
run1     7     40.4     58900     58900     59300    130048
run2     6     41.1     60500     60500     61200    130048
run3     6     42.0     62800     62800     63200    130048
pasca    1     42.0     58100     59300     59300    130048
---zona_pemicu_maksimum---
pra    m4_zone=10 m8_zone=13 mcpu_zone=16 mall_zone=21
run1   m4_zone=10 m8_zone=10 mcpu_zone=16 mall_zone=21
run2   m4_zone=10 m8_zone=10 mcpu_zone=16 mall_zone=21
run3   m4_zone=10 m8_zone=10 mcpu_zone=16 mall_zone=21
pasca  m4_zone=10 m8_zone=13 mcpu_zone=13 mall_zone=21
```

#### 3.8.3 Potongan mentah sampling_cold.log

Blok `22:34:41` (baseline sesudah jeda, sebelum G4):

```text
--- 22:34:41
  PID %CPU   RSS COMMAND
30224  100  3220 ps -eo pid,pcpu,rss,args --sort=-pcpu
30225  100  3604 head -5
32289 39.6 368224 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
17973  5.6 229324 /data/data/com.termux/files/usr/bin/bun --smol --no-install --no-env-file --no-warnings --use-system-ca --config=/data/data/com.termux/files/usr/lib/opencode/bunfig.toml --user-agent=opencode/latest/2.3.2/cli /data/data/com.termux/files/usr/lib/opencode/index.js
/sys/class/thermal/thermal_zone0/temp 32450
/sys/class/thermal/thermal_zone1/temp 33284
/sys/class/thermal/thermal_zone10/temp 50000
/sys/class/thermal/thermal_zone11/temp 39322
/sys/class/thermal/thermal_zone12/temp 49200
/sys/class/thermal/thermal_zone13/temp 51200
/sys/class/thermal/thermal_zone14/temp 34362
/sys/class/thermal/thermal_zone15/temp 49600
/sys/class/thermal/thermal_zone16/temp 52700
/sys/class/thermal/thermal_zone17/temp 49200
/sys/class/thermal/thermal_zone18/temp 45700
/sys/class/thermal/thermal_zone19/temp 45700
/sys/class/thermal/thermal_zone2/temp 33039
/sys/class/thermal/thermal_zone20/temp 0
/sys/class/thermal/thermal_zone21/temp 130048
/sys/class/thermal/thermal_zone22/temp 46300
/sys/class/thermal/thermal_zone23/temp 46700
/sys/class/thermal/thermal_zone24/temp 46300
/sys/class/thermal/thermal_zone25/temp 34031
/sys/class/thermal/thermal_zone26/temp 45100
/sys/class/thermal/thermal_zone27/temp 45900
/sys/class/thermal/thermal_zone28/temp 44800
/sys/class/thermal/thermal_zone29/temp 43600
/sys/class/thermal/thermal_zone3/temp 45700
/sys/class/thermal/thermal_zone30/temp 44800
/sys/class/thermal/thermal_zone31/temp 44800
/sys/class/thermal/thermal_zone32/temp 46300
/sys/class/thermal/thermal_zone33/temp 44800
/sys/class/thermal/thermal_zone34/temp 0
/sys/class/thermal/thermal_zone35/temp 39663
/sys/class/thermal/thermal_zone36/temp 37000
/sys/class/thermal/thermal_zone37/temp 31000
/sys/class/thermal/thermal_zone38/temp 31100
/sys/class/thermal/thermal_zone39/temp 27000
/sys/class/thermal/thermal_zone4/temp 48800
/sys/class/thermal/thermal_zone40/temp 27000
/sys/class/thermal/thermal_zone41/temp 27000
/sys/class/thermal/thermal_zone42/temp 27000
/sys/class/thermal/thermal_zone43/temp 27000
/sys/class/thermal/thermal_zone44/temp 27000
/sys/class/thermal/thermal_zone45/temp 27000
/sys/class/thermal/thermal_zone46/temp 0
/sys/class/thermal/thermal_zone47/temp 27000
/sys/class/thermal/thermal_zone48/temp 27000
/sys/class/thermal/thermal_zone49/temp 27000
/sys/class/thermal/thermal_zone5/temp 48000
/sys/class/thermal/thermal_zone50/temp 27000
/sys/class/thermal/thermal_zone51/temp 27000
/sys/class/thermal/thermal_zone52/temp 27000
/sys/class/thermal/thermal_zone6/temp 47700
/sys/class/thermal/thermal_zone7/temp 47700
/sys/class/thermal/thermal_zone8/temp 46900
/sys/class/thermal/thermal_zone9/temp 48000
```

Blok `22:35:00` (sesaat sebelum G4; menunjukkan pemanasan sebelum run-1):

```text
--- 22:35:00
  PID %CPU   RSS COMMAND
32289 39.5 368224 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
30636 33.3  3224 ps -eo pid,pcpu,rss,args --sort=-pcpu
17973  5.6 232936 /data/data/com.termux/files/usr/bin/bun --smol --no-install --no-env-file --no-warnings --use-system-ca --config=/data/data/com.termux/files/usr/lib/opencode/bunfig.toml --user-agent=opencode/latest/2.3.2/cli /data/data/com.termux/files/usr/lib/opencode/index.js
18019  2.7 289764 /data/data/com.termux/files/usr/bin/bun /data/data/com.termux/files/usr/lib/opencode/index.js serve --service
/sys/class/thermal/thermal_zone0/temp 32500
/sys/class/thermal/thermal_zone1/temp 33480
/sys/class/thermal/thermal_zone10/temp 53100
/sys/class/thermal/thermal_zone11/temp 40465
/sys/class/thermal/thermal_zone12/temp 51500
/sys/class/thermal/thermal_zone13/temp 53900
/sys/class/thermal/thermal_zone14/temp 34607
/sys/class/thermal/thermal_zone15/temp 52300
/sys/class/thermal/thermal_zone16/temp 54600
/sys/class/thermal/thermal_zone17/temp 52700
/sys/class/thermal/thermal_zone18/temp 48000
/sys/class/thermal/thermal_zone19/temp 47700
/sys/class/thermal/thermal_zone2/temp 33186
/sys/class/thermal/thermal_zone20/temp 0
/sys/class/thermal/thermal_zone21/temp 130048
/sys/class/thermal/thermal_zone22/temp 48200
/sys/class/thermal/thermal_zone23/temp 49800
/sys/class/thermal/thermal_zone24/temp 48600
/sys/class/thermal/thermal_zone25/temp 34222
/sys/class/thermal/thermal_zone26/temp 47500
/sys/class/thermal/thermal_zone27/temp 47800
/sys/class/thermal/thermal_zone28/temp 46700
/sys/class/thermal/thermal_zone29/temp 45500
/sys/class/thermal/thermal_zone3/temp 47700
/sys/class/thermal/thermal_zone30/temp 46300
/sys/class/thermal/thermal_zone31/temp 46700
/sys/class/thermal/thermal_zone32/temp 48600
/sys/class/thermal/thermal_zone33/temp 46700
/sys/class/thermal/thermal_zone34/temp 0
/sys/class/thermal/thermal_zone35/temp 40409
/sys/class/thermal/thermal_zone36/temp 37000
/sys/class/thermal/thermal_zone37/temp 31100
/sys/class/thermal/thermal_zone38/temp 31000
/sys/class/thermal/thermal_zone39/temp 0
/sys/class/thermal/thermal_zone4/temp 52300
/sys/class/thermal/thermal_zone40/temp 0
/sys/class/thermal/thermal_zone41/temp 0
/sys/class/thermal/thermal_zone42/temp 0
/sys/class/thermal/thermal_zone43/temp 0
/sys/class/thermal/thermal_zone44/temp 0
/sys/class/thermal/thermal_zone45/temp 0
/sys/class/thermal/thermal_zone46/temp 0
/sys/class/thermal/thermal_zone47/temp 32000
/sys/class/thermal/thermal_zone48/temp 32000
/sys/class/thermal/thermal_zone49/temp 33000
/sys/class/thermal/thermal_zone5/temp 51500
/sys/class/thermal/thermal_zone50/temp 0
/sys/class/thermal/thermal_zone51/temp 83000
/sys/class/thermal/thermal_zone52/temp 27000
/sys/class/thermal/thermal_zone6/temp 50400
/sys/class/thermal/thermal_zone7/temp 50400
/sys/class/thermal/thermal_zone8/temp 49200
/sys/class/thermal/thermal_zone9/temp 50400
```

Blok `22:36:32` (akhir run-3):

```text
--- 22:36:32
  PID %CPU   RSS COMMAND
32289 42.0 379212 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
32003 25.0  3220 ps -eo pid,pcpu,rss,args --sort=-pcpu
17973  5.6 211668 /data/data/com.termux/files/usr/bin/bun --smol --no-install --no-env-file --no-warnings --use-system-ca --config=/data/data/com.termux/files/usr/lib/opencode/bunfig.toml --user-agent=opencode/latest/2.3.2/cli /data/data/com.termux/files/usr/lib/opencode/index.js
18019  2.7 294144 /data/data/com.termux/files/usr/bin/bun /data/data/com.termux/files/usr/lib/opencode/index.js serve --service
/sys/class/thermal/thermal_zone0/temp 32647
/sys/class/thermal/thermal_zone1/temp 34068
/sys/class/thermal/thermal_zone10/temp 62800
/sys/class/thermal/thermal_zone11/temp 45324
/sys/class/thermal/thermal_zone12/temp 61200
/sys/class/thermal/thermal_zone13/temp 61600
/sys/class/thermal/thermal_zone14/temp 35989
/sys/class/thermal/thermal_zone15/temp 59300
/sys/class/thermal/thermal_zone16/temp 63200
/sys/class/thermal/thermal_zone17/temp 61200
/sys/class/thermal/thermal_zone18/temp 56200
/sys/class/thermal/thermal_zone19/temp 55000
/sys/class/thermal/thermal_zone2/temp 33676
/sys/class/thermal/thermal_zone20/temp 0
/sys/class/thermal/thermal_zone21/temp 130048
/sys/class/thermal/thermal_zone22/temp 56700
/sys/class/thermal/thermal_zone23/temp 58700
/sys/class/thermal/thermal_zone24/temp 57900
/sys/class/thermal/thermal_zone25/temp 35049
/sys/class/thermal/thermal_zone26/temp 54400
/sys/class/thermal/thermal_zone27/temp 55600
/sys/class/thermal/thermal_zone28/temp 53600
/sys/class/thermal/thermal_zone29/temp 52900
/sys/class/thermal/thermal_zone3/temp 56600
/sys/class/thermal/thermal_zone30/temp 53200
/sys/class/thermal/thermal_zone31/temp 54400
/sys/class/thermal/thermal_zone32/temp 56300
/sys/class/thermal/thermal_zone33/temp 53600
/sys/class/thermal/thermal_zone34/temp 0
/sys/class/thermal/thermal_zone35/temp 43978
/sys/class/thermal/thermal_zone36/temp 37000
/sys/class/thermal/thermal_zone37/temp 31500
/sys/class/thermal/thermal_zone38/temp 31500
/sys/class/thermal/thermal_zone39/temp 0
/sys/class/thermal/thermal_zone4/temp 59300
/sys/class/thermal/thermal_zone40/temp 0
/sys/class/thermal/thermal_zone41/temp 0
/sys/class/thermal/thermal_zone42/temp 0
/sys/class/thermal/thermal_zone43/temp 0
/sys/class/thermal/thermal_zone44/temp 0
/sys/class/thermal/thermal_zone45/temp 0
/sys/class/thermal/thermal_zone46/temp 0
/sys/class/thermal/thermal_zone47/temp 32000
/sys/class/thermal/thermal_zone48/temp 33000
/sys/class/thermal/thermal_zone49/temp 34000
/sys/class/thermal/thermal_zone5/temp 57700
/sys/class/thermal/thermal_zone50/temp 0
/sys/class/thermal/thermal_zone51/temp 83000
/sys/class/thermal/thermal_zone52/temp 27000
/sys/class/thermal/thermal_zone6/temp 57000
/sys/class/thermal/thermal_zone7/temp 57000
/sys/class/thermal/thermal_zone8/temp 55800
/sys/class/thermal/thermal_zone9/temp 57000
```

## 4. Tabel

### 4.1 Kondisi awal dan pemanasan sebelum run-1

| Waktu | Sumber | Zona 10 | Maks 8 zona | Maks zona CPU | pcpu llama |
|---|---|---:|---:|---:|---:|
| 22:34:25 | langkah 3 | 50,0 °C | 50,4 °C | tidak terbaca (zona 16 tidak termasuk `head -8`) | 39,6 |
| 22:34:41 | sampler | 50,0 °C | 51,2 °C | 52,7 °C (zona 16) | 39,6 |
| 22:35:00 | sampler, sebelum G4 | 53,1 °C | 53,9 °C | 54,6 °C (zona 16) | 39,5 |
| 22:35:03 | sampler, awal run-1 | 57,0 °C | 57,0 °C | 58,5 °C (zona 16) | 39,5 |

Pembanding sesi sebelumnya: suhu pra-run 53,5 °C (maks 4 zona) dan awal run-1 53,9 °C. Jadi langkah 3 memang lebih rendah, tetapi pada saat run-1 dimulai selisihnya hanya sekitar 0,8 °C dari awal run-1 sesi sebelumnya.

### 4.2 Tabel per run

| Run | Mulai | Selesai | Status | Task server | Total time | Maks 4 zona | Maks zona CPU | pcpu maks | Sampel |
|---|---|---|---:|---|---|---:|---:|---:|---:|---:|
| pra | 22:34:41 | 22:35:00 | — | — | — | 53,1 °C | 54,6 °C | 39,6 | 7 |
| run-1 | 22:35:01 | 22:35:32.120 | failed / `ProviderError` | 2062 (cancelled ~31,0 s) | tidak ada | 58,9 °C | 59,3 °C | 40,4 | 7 |
| run-2 | 22:35:32.120 | 22:36:02.152 | failed / `ProviderError` | 2100 (cancelled ~30,8 s) | tidak ada | 60,5 °C | 61,2 °C | 41,1 | 6 |
| run-3 | 22:36:02.152 | 22:36:32.188 | failed / `ProviderError` | 2127 (cancelled ~30,5 s) | tidak ada | 62,8 °C | 63,2 °C | 42,0 | 6 |
| pasca | 22:36:36 | — | — | — | — | 58,1 °C | 59,3 °C | 42,0 | 1 |

Catatan:

- “Maks 4 zona” = maksimum zona 0, 1, 10, 11 (set yang sama dengan sesi sebelumnya).
- “Maks zona CPU” = maksimum zona 10, 12, 13, 15, 16, 17. Zona pemicu selalu zona 16.
- `mall` (semua zona) tidak dipakai karena selalu 130.048 dari zona 21 (`usb-conn-therm`) dan kadang zona 51 = 83.000; tipe zona 51 tidak dibaca pada sesi ini.
- `pcpu` berasal dari `ps`; nilainya berubah lambat dan tidak dianggap utilisasi instan.

## 5. Kriteria dan interpretasi

### 5.1 Status dingin

- **Terbukti dingin pada langkah 3**: zona 10 = 50,0 °C, lebih rendah 3,5 °C daripada 53,5 °C dari sesi sebelumnya.
- **Tidak terbukti tetap dingin saat run-1 dimulai**: 22:35:00 zona 10 = 53,1 °C dan maks zona CPU = 54,6 °C; 22:35:03 zona 10 = 57,0 °C dan maks zona CPU = 58,5 °C.
- Jadi keuntungan dingin hilang dalam sekitar 35 detik antara langkah 3 dan awal run-1. Uji ini tidak berhasil mempertahankan kondisi dingin sampai run pertama benar-benar berjalan.

### 5.2 Hubungan panas dengan kegagalan

- Run-1, yang paling dingin dalam sesi ini (awal run 53,1 °C; maks 58,9 °C), juga **failed**.
- Run-2 dan run-3 yang lebih hangat (maks 60,5 °C dan 62,8 °C) juga **failed**.
- Tidak ada run `completed` pada kondisi dingin maupun hangat dalam sesi ini. Pola “dingin berhasil, hangat gagal” atau sebaliknya **tidak teramati**.
- Semua run berakhir dengan `cancel task` setelah sekitar 30 detik. Ini konsisten dengan batas waktu, sehingga efek panas tidak dapat dipisahkan dari efek batas waktu pada sesi ini.
- Karena hanya ada satu sesi G4, kondisi dingin tidak bertahan, dan tidak ada run berhasil sebagai pembanding, kesimpulan yang diizinkan adalah **belum cukup bukti**.

### 5.3 Yang terbukti dan yang tidak

| Pernyataan | Status | Dasar |
|---|---|---|
| Suhu turun ke 50,0 °C setelah jeda 10 menit | **terbukti oleh output** | langkah 3, zona 10 |
| Suhu naik kembali sebelum/selama run | **terbukti oleh output** | sampler 22:35:00 dan 22:35:03 |
| Semua run gagal | **terbukti oleh output** | G4 0/3 completed |
| Request dibatalkan sekitar 30 detik | **terbukti oleh output** | `cancel task` 2062/2100/2127 |
| Panas menyebabkan kegagalan | **belum cukup bukti** | run-1 juga gagal; tidak ada run berhasil; satu sesi |
| Panas tidak terkait dengan kegagalan | **belum cukup bukti** | kondisi dingin tidak bertahan; batas waktu ~30 detik sebagai pembaur |
| Kapasitas perangkat tidak cukup | **tidak didukung output** | tidak ada angka kapasitas baru yang diukur di sesi ini |
| Frekuensi CPU/throttle berubah | **tidak terbaca** | tidak ada pembacaan `scaling_cur_freq`/status throttle |
| Suhu seluruh zona perangkat | **tidak terbaca seluruhnya** | tipe zona 21/51 tidak dibaca; banyak zona bernilai 0 |

## 6. Kesimpulan

**Kesimpulan: belum cukup bukti.**

- Kondisi dingin berhasil dibuat pada langkah 3 (50,0 °C vs 53,5 °C), tetapi tidak bertahan sampai run-1 dimulai. Pada 22:35:00, suhu sudah 53,1 °C (zona 10) dan 54,6 °C (maks zona CPU); pada 22:35:03 sudah 57,0 °C dan 58,5 °C.
- Run-1 yang paling dingin juga gagal, sehingga data **tidak mendukung** hipotesis bahwa panas adalah penyebab utama kegagalan. Namun, data juga **belum membuktikan** panas tidak terkait, karena kondisi dingin tidak benar-benar dipertahankan, hanya ada satu sesi G4, dan semua run berakhir sekitar 30 detik.
- G4 pada sesi ini **tidak lulus**: 0 dari 3 run `completed`. Tidak ada klaim PASS.
- Rekomendasi faktual: uji cold start perlu diulang dengan G4 dijalankan segera setelah pembacaan dingin, atau dengan menunggu suhu benar-benar rendah dan stabil, serta dengan variabel batas waktu yang dikendalikan.

## 7. Pertanyaan keputusan untuk owner

1. Apakah QA diizinkan mengulang uji cold start dengan G4 dijalankan **tepat setelah** pembacaan suhu dingin, tanpa jeda 35 detik yang membuat suhu naik kembali?
2. Apakah QA diizinkan menetapkan ambang dingin yang lebih tegas (misalnya zona 10 ≤ 45 °C) dan menunggu sampai suhu stabil sebelum run-1?
3. Apakah QA diizinkan memakai batas timeout yang sama dengan sesi pembanding (misalnya 60 detik) agar hasil tidak didominasi pembatalan ~30 detik?
4. Apakah QA diizinkan menjalankan satu sesi hangat pembanding dengan kondisi awal yang setara dan sampler yang sama, untuk perbandingan langsung?
5. Apakah QA diizinkan membaca tipe semua thermal zone dan frekuensi CPU selama run untuk memisahkan outlier zona 21/51 dan mendeteksi throttle?
6. Apakah owner ingin G4 sesi ini dinyatakan FAIL, atau menunggu uji tambahan sebelum mengambil keputusan?

## 8. Risiko yang tersisa

- Kondisi dingin hilang sebelum run-1; suhu awal run-1 (53,1 °C) hanya sekitar 0,8 °C lebih rendah daripada awal run-1 sesi sebelumnya (53,9 °C).
- Langkah 3 hanya membaca 8 zona pertama; zona CPU 16 tidak termasuk, sehingga “dingin” pada langkah 3 tidak mencakup seluruh zona CPU.
- Hanya satu sesi G4; tidak ada run berhasil pembanding.
- Semua run dibatalkan sekitar 30 detik; efek batas waktu tidak dipisahkan dari efek panas.
- Interval sampler efektif sekitar 3–5 detik, bukan tepat 2 detik; lonjakan singkat bisa terlewat.
- Hanya 27 blok sampling; satu blok pasca-run.
- Nilai maksimum semua zona didominasi outlier zona 21 (130.048) dan zona 51 (83.000); tipe zona 51 tidak dibaca.
- Banyak zona bernilai 0; nilai 0 tidak ditafsirkan sebagai 0 °C.
- `ps %CPU` bukan utilisasi instan.
- Tidak ada data frekuensi CPU, governor, atau status throttling.
- Perangkat dipakai bersama proses lain (`bun`/opencode); tidak ada isolasi CPU atau I/O.
- Skrip G4 menambah 3 entri ke `g4_audit.jsonl` di tmp dan `llama-server.log` bertambah; file proyek lain tidak diubah.
- G4 tidak boleh dinyatakan PASS dari satu sesi ini.
