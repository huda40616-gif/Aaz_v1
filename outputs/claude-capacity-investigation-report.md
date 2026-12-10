# Laporan Investigasi Kapasitas Perangkat dan Konfigurasi llama-server

Tanggal: 2026-12-03 (WIB, UTC+7). Lingkup: `~/agentic-ai-zero`, Termux/Android ARM64.

## 1. Batasan pelaksanaan

- QA read-only. Satu-satunya file yang ditulis adalah laporan ini.
- Tidak mengubah kode, test, konfigurasi, skrip, timeout, atau `AAZ_TIMEOUT_SECONDS`.
- Tidak memulai, menghentikan, atau memulai ulang `llama-server`; tidak menghentikan proses apa pun.
- Tidak menjalankan `AgentLoop.resume()`, tool nyata, shell action, G4, atau beban inferensi tambahan.
- Tidak ada request selain loopback; pada sesi ini tidak ada request jaringan sama sekali.
- Tidak membaca `.env`, `opencode.json`, `freellmapi-secret-plan.json`, atau environment variable secara keseluruhan.
- Tidak menjalankan `git add/commit/reset/checkout/stash`.
- Langkah 1–7 dijalankan sesuai perintah. Langkah 5c–5e adalah pembacaan read-only tambahan untuk menafsirkan suhu dan status throttling; bukan inferensi baru.

## 2. Ringkasan eksekutif

- Perangkat memiliki **8 logical processor**. `/proc/cpuinfo` tidak mengekspos `model name` atau `Hardware`, hanya daftar `processor`.
- RAM total **7.577.912 kB** (~7,23 GiB), tersedia **2.332.148 kB** (~2,22 GiB). Swap total **12.582.908 kB** (~12,0 GiB), bebas **10.312.700 kB** (~9,83 GiB), sehingga terpakai sekitar **2.270.208 kB** (~2,17 GiB).
- Model berukuran **428.730.208 byte** (~408,9 MiB); RSS `llama-server` stabil **380.748 kB** (~371,8 MiB) selama snapshot 60 detik.
- `llama-server` berjalan dengan flag eksplisit: `-m ... --host 127.0.0.1 --port 8080 -c 2048`. Tidak ada `-np`, `-t`, `-ngl`, atau `--parallel` eksplisit pada argumen proses.
- Log startup menunjukkan default runtime: `n_threads = 8`, `n_slots = 4`, `n_ctx_slot = 2048`, `kv_unified = 'true'`, listening di `http://127.0.0.1:8080`.
- Suhu zona CPU yang terbaca sekitar **49,6–53,5 °C**. Semua `cooling_device` yang diperiksa memiliki `cur_state = 0`; tidak ada indikasi throttling aktif dari antarmuka tersebut pada saat snapshot.
- Ada pembacaan sensor outlier `usb-conn-therm = 130048` (130,048 jika satuan millidegree). Nilai ini tidak dapat dipakai untuk menyimpulkan suhu CPU.
- Timing historis di log memperlihatkan variasi besar: `total time` 3.421,63–38.124,04 ms untuk task dengan jumlah token mirip. Penyebab variasi **belum terbukti** dari data ini.

## 3. Output mentah per langkah

### Langkah 1 — konfigurasi proses llama-server

Perintah:

```bash
ps -eo pid,args | grep "[l]lama-server"
```

Output mentah:

```text
32289 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
```

Fakta flag:

| Flag | Nilai | Sumber |
|---|---|---|
| `-m` | `/data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf` | argumen proses |
| `--host` | `127.0.0.1` | argumen proses |
| `--port` | `8080` | argumen proses |
| `-c` | `2048` | argumen proses |
| `-np`, `-t`, `-ngl`, `--parallel` | tidak ada | argumen proses |

### Langkah 2 — konfigurasi startup dari log

Perintah:

```bash
grep -iE "n_threads|n_slots|n_ctx|threadpool|kv_unified|offload|cpu|model loaded|listening" ~/llama-server.log | head -30
```

Output mentah:

```text
0.01.177.998 I cmn          init: llama threadpool init, n_threads = 8
0.43.024.886 I srv    load_model: initializing, n_slots = 4, n_ctx_slot = 2048, kv_unified = 'true'
0.43.060.642 I srv  server_run_i: model loaded
0.43.061.722 I srv  server_on_li: listening on http://127.0.0.1:8080
```

Catatan: baris `offload`/GPU tidak muncul pada 30 baris pertama hasil filter ini. Tidak ada klaim mengenai offload GPU.

### Langkah 3 — kapasitas CPU

#### 3a. Jumlah processor

Perintah:

```bash
nproc; echo "rc=$?"
```

Output mentah:

```text
8
rc=0
```

#### 3b. Informasi CPU

Perintah:

```bash
cat /proc/cpuinfo | grep -E "^processor|model name|Hardware" | head -20; echo "rc=$?"
```

Output mentah:

```text
processor	: 0
processor	: 1
processor	: 2
processor	: 3
processor	: 4
processor	: 5
processor	: 6
processor	: 7
rc=0
```

Catatan: tidak ada baris `model name` atau `Hardware` yang lolos filter. Model CPU **tidak terbaca** dari `/proc/cpuinfo`.

### Langkah 4 — memori dan ukuran model

#### 4a. Memori

Perintah:

```bash
cat /proc/meminfo | grep -E "MemTotal|MemAvailable|SwapTotal|SwapFree"; echo "rc=$?"
```

Output mentah:

```text
MemTotal:        7577912 kB
MemAvailable:    2332148 kB
SwapTotal:      12582908 kB
SwapFree:       10312700 kB
rc=0
```

#### 4b. Ukuran model

Perintah:

```bash
ls -la ~/agentic-ai-zero/models/
```

Output mentah:

```text
total 419108
drwx------.  2 u0_a235 u0_a235      3452 Dec  2 04:30 .
drwx------. 21 u0_a235 u0_a235      8192 Dec  2 21:12 ..
-rw-------.  1 u0_a235 u0_a235 428730208 Dec  2 04:32 qwen2.5-0.5b-instruct-q4_0.gguf
```

Hanya ada satu file model pada direktori tersebut.

### Langkah 5 — suhu dan throttling

#### 5a. Isi `/sys/class/thermal/`

Perintah:

```bash
ls /sys/class/thermal/ 2>/dev/null | head; echo "rc=$?"
```

Output mentah:

```text
cooling_device0
cooling_device1
cooling_device10
cooling_device11
cooling_device12
cooling_device13
cooling_device14
cooling_device15
cooling_device16
cooling_device17
rc=0
```

Catatan: `head` menampilkan cooling device lebih dulu secara alfabetis; thermal zone tidak terlihat pada 10 baris ini.

#### 5b. Suhu tiap thermal zone

Perintah:

```bash
for z in /sys/class/thermal/thermal_zone*/temp; do echo "$z: $(cat $z 2>/dev/null)"; done 2>/dev/null | head -20
```

Output mentah:

```text
/sys/class/thermal/thermal_zone0/temp: 33186
/sys/class/thermal/thermal_zone1/temp: 34411
/sys/class/thermal/thermal_zone10/temp: 51500
/sys/class/thermal/thermal_zone11/temp: 41279
/sys/class/thermal/thermal_zone12/temp: 50000
/sys/class/thermal/thermal_zone13/temp: 53100
/sys/class/thermal/thermal_zone14/temp: 35885
/sys/class/thermal/thermal_zone15/temp: 51200
/sys/class/thermal/thermal_zone16/temp: 53900
/sys/class/thermal/thermal_zone17/temp: 51500
/sys/class/thermal/thermal_zone18/temp: 47300
/sys/class/thermal/thermal_zone19/temp: 46900
/sys/class/thermal/thermal_zone2/temp: 34117
/sys/class/thermal/thermal_zone20/temp: 0
/sys/class/thermal/thermal_zone21/temp: 130048
/sys/class/thermal/thermal_zone22/temp: 47500
/sys/class/thermal/thermal_zone23/temp: 48200
/sys/class/thermal/thermal_zone24/temp: 47800
/sys/class/thermal/thermal_zone25/temp: 35360
/sys/class/thermal/thermal_zone26/temp: 46700
```

#### 5c. Tambahan read-only — tipe thermal zone

Perintah:

```bash
for z in /sys/class/thermal/thermal_zone*/; do printf "%s type=%s temp=%s\n" "$z" "$(cat $z/type 2>/dev/null)" "$(cat $z/temp 2>/dev/null)"; done 2>/dev/null | head -30
```

Output mentah:

```text
/sys/class/thermal/thermal_zone0/ type=pa-therm1 temp=33088
/sys/class/thermal/thermal_zone1/ type=pa-therm0 temp=34411
/sys/class/thermal/thermal_zone10/ type=cpuss-0 temp=51500
/sys/class/thermal/thermal_zone11/ type=sdm-skin-therm temp=41220
/sys/class/thermal/thermal_zone12/ type=cpuss-1 temp=49600
/sys/class/thermal/thermal_zone13/ type=cpu-1-0 temp=53100
/sys/class/thermal/thermal_zone14/ type=chg-therm temp=35677
/sys/class/thermal/thermal_zone15/ type=cpu-1-1 temp=50800
/sys/class/thermal/thermal_zone16/ type=cpu-1-2 temp=53500
/sys/class/thermal/thermal_zone17/ type=cpu-1-3 temp=51900
/sys/class/thermal/thermal_zone18/ type=gpuss-0 temp=47300
/sys/class/thermal/thermal_zone19/ type=gpuss-1 temp=46500
/sys/class/thermal/thermal_zone2/ type=quiet-therm temp=34019
/sys/class/thermal/thermal_zone20/ type=zeroc-0 temp=0
/sys/class/thermal/thermal_zone21/ type=usb-conn-therm temp=130048
/sys/class/thermal/thermal_zone22/ type=mapss-1 temp=47500
/sys/class/thermal/thermal_zone23/ type=cwlan temp=48600
/sys/class/thermal/thermal_zone24/ type=audio temp=48200
/sys/class/thermal/thermal_zone25/ type=xo-therm temp=35226
/sys/class/thermal/thermal_zone26/ type=ddr temp=47100
/sys/class/thermal/thermal_zone27/ type=q6-hvx temp=47500
/sys/class/thermal/thermal_zone28/ type=camera temp=46700
/sys/class/thermal/thermal_zone29/ type=mdm-core0 temp=45500
/sys/class/thermal/thermal_zone3/ type=mapss-0 temp=47700
/sys/class/thermal/thermal_zone30/ type=mdm-core1 temp=45900
/sys/class/thermal/thermal_zone31/ type=mdm-vec temp=46700
/sys/class/thermal/thermal_zone32/ type=mdm-scl temp=47800
/sys/class/thermal/thermal_zone33/ type=video temp=46300
/sys/class/thermal/thermal_zone34/ type=zeroc-1 temp=0
/sys/class/thermal/thermal_zone35/ type=pm6125_tz temp=41512
```

Catatan pembacaan:

- Zona CPU (`cpuss-0`, `cpuss-1`, `cpu-1-0`..`cpu-1-3`) menunjukkan nilai 49.600–53.500. Dengan konvensi sysfs millidegree, itu sekitar 49,6–53,5 °C.
- `usb-conn-therm = 130048` adalah outlier. Nilainya tidak dapat ditafsirkan sebagai suhu CPU tanpa dokumentasi sensor; statusnya **tidak terbaca/tidak dapat ditafsirkan**.
- `zeroc-0` dan `zeroc-1` bernilai 0; itu bukan bukti suhu 0 °C, melainkan nilai placeholder/tidak terbaca.
- `temp` zone20 yang 0 pada langkah 5b juga tidak dianggap suhu valid.

#### 5d. Tambahan read-only — status cooling device

Perintah:

```bash
for c in /sys/class/thermal/cooling_device*/; do printf "%s type=%s cur=%s max=%s\n" "$c" "$(cat $c/type 2>/dev/null)" "$(cat $c/cur_state 2>/dev/null)" "$(cat $c/max_state 2>/dev/null)"; done 2>/dev/null | head -30
```

Output mentah:

```text
/sys/class/thermal/cooling_device0/ type=cpufreq-cpu0 cur=0 max=9
/sys/class/thermal/cooling_device1/ type=cpufreq-cpu6 cur=0 max=9
/sys/class/thermal/cooling_device10/ type=pause-cpu1 cur=0 max=1
/sys/class/thermal/cooling_device11/ type=pause-cpu2 cur=0 max=1
/sys/class/thermal/cooling_device12/ type=pause-cpu3 cur=0 max=1
/sys/class/thermal/cooling_device13/ type=pause-cpu4 cur=0 max=1
/sys/class/thermal/cooling_device14/ type=pause-cpu5 cur=0 max=1
/sys/class/thermal/cooling_device15/ type=thermal-pause-2 cur=0 max=1
/sys/class/thermal/cooling_device16/ type=pause-cpu6 cur=0 max=1
/sys/class/thermal/cooling_device17/ type=thermal-pause-40 cur=0 max=1
/sys/class/thermal/cooling_device18/ type=thermal-pause-4 cur=0 max=1
/sys/class/thermal/cooling_device19/ type=thermal-pause-10 cur=0 max=1
/sys/class/thermal/cooling_device2/ type=ufs1 cur=0 max=2
/sys/class/thermal/cooling_device20/ type=thermal-pause-20 cur=0 max=1
/sys/class/thermal/cooling_device21/ type=pause-cpu7 cur=0 max=1
/sys/class/thermal/cooling_device22/ type=thermal-pause-80 cur=0 max=1
/sys/class/thermal/cooling_device23/ type=thermal-pause-8 cur=0 max=1
/sys/class/thermal/cooling_device24/ type=cpu-hotplug1 cur=0 max=1
/sys/class/thermal/cooling_device25/ type=cpu-hotplug2 cur=0 max=1
/sys/class/thermal/cooling_device26/ type=cpu-hotplug3 cur=0 max=1
/sys/class/thermal/cooling_device27/ type=cpu-hotplug5 cur=0 max=1
/sys/class/thermal/cooling_device28/ type=cpu-hotplug6 cur=0 max=1
/sys/class/thermal/cooling_device29/ type=cpu-hotplug4 cur=0 max=1
/sys/class/thermal/cooling_device3/ type=rpm-smd-cdev cur=0 max=7
/sys/class/thermal/cooling_device30/ type=cpu-hotplug7 cur=0 max=1
/sys/class/thermal/cooling_device31/ type=panel0-backlight cur=0 max=255
/sys/class/thermal/cooling_device32/ type=devfreq-5900000.qcom,kgsl-3d0 cur=0 max=5
/sys/class/thermal/cooling_device33/ type=devfreq-vdd-cdev cur=0 max=5
/sys/class/thermal/cooling_device34/ type=cdsp_hw cur=0 max=1
/sys/class/thermal/cooling_device35/ type=cdsp cur=0 max=4
```

#### 5e. Tambahan read-only — cooling device dengan state bukan nol

Perintah:

```bash
grep -H . /sys/class/thermal/cooling_device*/cur_state 2>/dev/null | grep -v ':0$'; echo "rc=$?"
```

Output mentah:

```text
rc=1
```

Catatan: `rc=1` berarti tidak ada baris yang lolos filter, yaitu tidak ada `cur_state` bukan nol pada saat pembacaan. Ini bukan bukti bahwa throttling tidak pernah terjadi; ini hanya status sesaat.

### Langkah 6 — snapshot beban 60 detik tanpa inferensi baru

Perintah:

```bash
for i in 1 2 3 4 5 6; do date +%T; ps -eo pid,pcpu,rss,args --sort=-pcpu | head -6; sleep 10; done
```

Output mentah:

```text
22:06:21
  PID %CPU   RSS COMMAND
32289 40.4 380748 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
23881 37.5  3192 /data/data/com.termux/files/usr/bin/bash -c for i in 1 2 3 4 5 6; do date +%T; ps -eo pid,pcpu,rss,args --sort=-pcpu | head -6; sleep 10; done
17973  5.2 230712 /data/data/com.termux/files/usr/bin/bun --smol --no-install --no-env-file --no-warnings --use-system-ca --config=/data/data/com.termux/files/usr/lib/opencode/bunfig.toml --user-agent=opencode/latest/2.3.2/cli /data/data/com.termux/files/usr/lib/opencode/index.js
18019  2.6 264488 /data/data/com.termux/files/usr/bin/bun /data/data/com.termux/files/usr/lib/opencode/index.js serve --service
30625  0.0  1620 /data/data/com.termux/files/usr/bin/bash -l
22:06:31
  PID %CPU   RSS COMMAND
32289 40.4 380748 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
17973  5.2 234084 /data/data/com.termux/files/usr/bin/bun --smol --no-install --no-env-file --no-warnings --use-system-ca --config=/data/data/com.termux/files/usr/lib/opencode/bunfig.toml --user-agent=opencode/latest/2.3.2/cli /data/data/com.termux/files/usr/lib/opencode/index.js
18019  2.6 263124 /data/data/com.termux/files/usr/bin/bun /data/data/com.termux/files/usr/lib/opencode/index.js serve --service
23881  0.2  3196 /data/data/com.termux/files/usr/bin/bash -c for i in 1 2 3 4 5 6; do date +%T; ps -eo pid,pcpu,rss,args --sort=-pcpu | head -6; sleep 10; done
30625  0.0  1620 /data/data/com.termux/files/usr/bin/bash -l
22:06:42
  PID %CPU   RSS COMMAND
23933  100  3224 ps -eo pid,pcpu,rss,args --sort=-pcpu
32289 40.4 380748 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
17973  5.2 231960 /data/data/com.termux/files/usr/bin/bun --smol --no-install --no-env-file --no-warnings --use-system-ca --config=/data/data/com.termux/files/usr/lib/opencode/bunfig.toml --user-agent=opencode/latest/2.3.2/cli /data/data/com.termux/files/usr/lib/opencode/index.js
18019  2.6 258816 /data/data/com.termux/files/usr/bin/bun /data/data/com.termux/files/usr/lib/opencode/index.js serve --service
23881  0.1  3196 /data/data/com.termux/files/usr/bin/bash -c for i in 1 2 3 4 5 6; do date +%T; ps -eo pid,pcpu,rss,args --sort=-pcpu | head -6; sleep 10; done
22:06:52
  PID %CPU   RSS COMMAND
32289 40.3 380748 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
17973  5.2 237808 /data/data/com.termux/files/usr/bin/bun --smol --no-install --no-env-file --no-warnings --use-system-ca --config=/data/data/com.termux/files/usr/lib/opencode/bunfig.toml --user-agent=opencode/latest/2.3.2/cli /data/data/com.termux/files/usr/lib/opencode/index.js
18019  2.6 258704 /data/data/com.termux/files/usr/bin/bun /data/data/com.termux/files/usr/lib/opencode/index.js serve --service
23881  0.0  3196 /data/data/com.termux/files/usr/bin/bash -c for i in 1 2 3 4 5 6; do date +%T; ps -eo pid,pcpu,rss,args --sort=-pcpu | head -6; sleep 10; done
30625  0.0  1620 /data/data/com.termux/files/usr/bin/bash -l
22:07:02
  PID %CPU   RSS COMMAND
32289 40.3 380748 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
17973  5.2 237784 /data/data/com.termux/files/usr/bin/bun --smol --no-install --no-env-file --no-warnings --use-system-ca --config=/data/data/com.termux/files/usr/lib/opencode/bunfig.toml --user-agent=opencode/latest/2.3.2/cli /data/data/com.termux/files/usr/lib/opencode/index.js
18019  2.6 258704 /data/data/com.termux/files/usr/bin/bun /data/data/com.termux/files/usr/lib/opencode/index.js serve --service
23881  0.0  3196 /data/data/com.termux/files/usr/bin/bash -c for i in 1 2 3 4 5 6; do date +%T; ps -eo pid,pcpu,rss,args --sort=-pcpu | head -6; sleep 10; done
30625  0.0  1620 /data/data/com.termux/files/usr/bin/bash -l
22:07:12
  PID %CPU   RSS COMMAND
32289 40.3 380748 llama-server -m /data/data/com.termux/files/home/agentic-ai-zero/models/qwen2.5-0.5b-instruct-q4_0.gguf --host 127.0.0.1 --port 8080 -c 2048
23969 33.3  3228 ps -eo pid,pcpu,rss,args --sort=-pcpu
17973  5.2 202908 /data/data/com.termux/files/usr/bin/bun --smol --no-install --no-env-file --no-warnings --use-system-ca --config=/data/data/com.termux/files/usr/lib/opencode/bunfig.toml --user-agent=opencode/latest/2.3.2/cli /data/data/com.termux/files/usr/lib/opencode/index.js
18019  2.6 258696 /data/data/com.termux/files/usr/bin/bun /data/data/com.termux/files/usr/lib/opencode/index.js serve --service
23881  0.0  3196 /data/data/com.termux/files/usr/bin/bash -c for i in 1 2 3 4 5 6; do date +%T; ps -eo pid,pcpu,rss,args --sort=-pcpu | head -6; sleep 10; done
```

Catatan pembacaan:

- RSS `llama-server` tetap `380748` kB pada keenam snapshot.
- `%CPU` `llama-server` tercatat 40,3–40,4 sepanjang snapshot. Nilai `ps` adalah rata-rata seumur proses, bukan utilisasi instan pada detik snapshot.
- `ps` dan proses `bash` pengukur sesekali muncul dengan `%CPU` tinggi; itu artefak pengukuran, bukan beban aplikasi.
- Proses non-llama yang menetap adalah `bun` dengan `%CPU` 2,6–5,2 dan RSS sekitar 202.908–264.488 kB.
- Tidak ada inferensi baru yang dijalankan selama snapshot.

### Langkah 7 — ringkasan timing terakhir dari server

Perintah:

```bash
grep -E "total time|prompt eval|eval time" ~/llama-server.log | tail -n 12
```

Output mentah:

```text
271.20.630.978 I slot print_timing: id  0 | task 1695 | prompt eval time =     199.83 ms /     1 tokens (  199.83 ms per token,     5.00 tokens per second)
271.20.631.116 I slot print_timing: id  0 | task 1695 |        eval time =    3221.80 ms /    42 tokens (   78.58 ms per token,    12.73 tokens per second)
271.20.631.139 I slot print_timing: id  0 | task 1695 |       total time =    3421.63 ms /    43 tokens
271.26.395.328 I slot print_timing: id  0 | task 1738 | prompt eval time =     163.50 ms /     1 tokens (  163.50 ms per token,     6.12 tokens per second)
271.26.395.611 I slot print_timing: id  0 | task 1738 |        eval time =    5584.06 ms /    40 tokens (  143.18 ms per token,     6.98 tokens per second)
271.26.395.823 I slot print_timing: id  0 | task 1738 |       total time =    5747.56 ms /    41 tokens
282.17.485.382 I slot print_timing: id  0 | task 1779 | prompt eval time =    2577.55 ms /     1 tokens ( 2577.55 ms per token,     0.39 tokens per second)
282.17.485.412 I slot print_timing: id  0 | task 1779 |        eval time =   28748.26 ms /    46 tokens (  638.85 ms per token,     1.57 tokens per second)
282.17.485.415 I slot print_timing: id  0 | task 1779 |       total time =   31325.81 ms /    47 tokens
283.56.646.728 I slot print_timing: id  1 | task 1899 | prompt eval time =     894.02 ms /     1 tokens (  894.02 ms per token,     1.12 tokens per second)
283.56.646.753 I slot print_timing: id  1 | task 1899 |        eval time =   37230.02 ms /    41 tokens (  930.75 ms per token,     1.07 tokens per second)
283.56.646.755 I slot print_timing: id  1 | task 1899 |       total time =   38124.04 ms /    42 tokens
```

Fakta timing:

| Task | Prompt eval | Eval time | Total time | Token | Laju eval |
|---|---:|---:|---:|---:|---:|
| 1695 | 199,83 ms | 3.221,80 ms | 3.421,63 ms | 42 | 12,73 tok/s |
| 1738 | 163,50 ms | 5.584,06 ms | 5.747,56 ms | 40 | 6,98 tok/s |
| 1779 | 2.577,55 ms | 28.748,26 ms | 31.325,81 ms | 46 | 1,57 tok/s |
| 1899 | 894,02 ms | 37.230,02 ms | 38.124,04 ms | 41 | 1,07 tok/s |

Task 1826 tidak muncul dalam 12 baris timing karena task tersebut dibatalkan dan tidak menghasilkan `total time`. Variasi laju eval dari 12,73 menjadi 1,07 tok/s adalah fakta dari log, bukan hasil pengukuran baru.

## 4. Tabel ringkas

| Metrik | Nilai terbaca | Keterangan |
|---|---|---|
| CPU | 8 logical processor | `nproc = 8`; model/Hardware tidak terbaca dari `/proc/cpuinfo` |
| RAM total | 7.577.912 kB (~7,23 GiB) | `/proc/meminfo` |
| RAM tersedia | 2.332.148 kB (~2,22 GiB) | snapshot saat pemeriksaan |
| Swap total | 12.582.908 kB (~12,0 GiB) | `/proc/meminfo` |
| Swap bebas | 10.312.700 kB (~9,83 GiB) | `/proc/meminfo` |
| Swap terpakai (turunan) | ~2.270.208 kB (~2,17 GiB) | `SwapTotal - SwapFree` |
| Suhu CPU terbaca | ~49,6–53,5 °C | zona `cpuss-0/1`, `cpu-1-0..3`; asumsi satuan millidegree |
| Suhu lain | 41,2 °C (`sdm-skin`), 46,5–47,3 °C (GPU), 35,3 °C (`xo-therm`) | nilai terbaca |
| Sensor outlier | `usb-conn-therm = 130048` | tidak dapat ditafsirkan sebagai suhu CPU |
| Sensor nol/placeholder | `zeroc-0 = 0`, `zeroc-1 = 0` | tidak terbaca |
| Cooling state | semua `cur_state = 0` | tidak ada throttling aktif pada pembacaan sesaat |
| Ukuran model | 428.730.208 byte (~408,9 MiB) | satu file model |
| RSS llama-server | 380.748 kB (~371,8 MiB) | stabil selama 60 detik |
| Flag llama-server | `--host 127.0.0.1 --port 8080 -c 2048` | tanpa `-np`, `-t`, `-ngl`, `--parallel` eksplisit |
| Slot/thread runtime | `n_threads=8`, `n_slots=4`, `n_ctx_slot=2048`, `kv_unified=true` | dari log startup |
| Beban non-llama | `bun` 2,6–5,2% CPU; RSS ~203–264 MB | dari snapshot |
| Variasi timing historis | total 3.421,63–38.124,04 ms | log server, bukan inferensi baru |

## 5. Faktor yang mungkin berkontribusi

| Faktor | Tanda | Dasar |
|---|---|---|
| 8 thread server pada perangkat 8 CPU | **terbukti oleh output** untuk konfigurasi; dampak = **dugaan** | `n_threads = 8`, `nproc = 8` |
| 4 slot paralel | **terbukti oleh output** untuk konfigurasi; dampak = **dugaan** | `n_slots = 4`, `kv_unified = true` |
| RAM tersedia 2,22 GiB dengan model 409 MiB dan RSS 372 MiB | **terbukti oleh output**; indikasi kapasitas memadai | `/proc/meminfo`, `ls`, snapshot RSS |
| Swap terpakai ~2,17 GiB | **terbukti oleh output**; pengaruh ke latensi = **tidak terbaca** | turunan `SwapTotal - SwapFree`; tidak ada bukti swap thrash |
| Suhu CPU 49,6–53,5 °C | **terbukti oleh output**; apakah memicu throttle = **tidak terbaca** | zona thermal; ambang throttle tidak dibaca |
| Cooling device `cur_state = 0` | **terbukti oleh output**; tidak ada indikasi throttle aktif saat snapshot | `grep` state bukan nol menghasilkan `rc=1` |
| Outlier `usb-conn-therm = 130048` | **terbukti oleh output**; makna = **tidak terbaca** | nilai ekstrem, bukan zona CPU |
| Variasi throughput 12,73 → 1,07 tok/s | **terbukti oleh output**; penyebab = **dugaan/tidak terbaca** | 12 baris timing terakhir |
| Prompt eval 163,50–2.577,55 ms untuk 1 token | **terbukti oleh output**; penyebab = **dugaan/tidak terbaca** | log timing |
| Proses `bun` 2,6–5,2% CPU | **terbukti oleh output** pada snapshot; kontribusi = **dugaan kecil** | snapshot `ps`; bukan pengukuran saat inferensi |
| Frekuensi CPU/DVFS aktual | **tidak terbaca** | tidak ada pembacaan `scaling_cur_freq`/`cpuinfo_max_freq` |
| Antrean/slot saat run tertentu | **tidak terbaca** | tidak ada sampling per-task saat inferensi |
| Offload GPU | **tidak terbaca** | baris offload tidak muncul pada filter startup; tidak ada klaim |
| Model 0,5B kuantisasi Q4_0 | **terbukti oleh output** (nama/ukuran file); dampak = **dugaan** | nama file dan ukuran 409 MiB |

## 6. Kesimpulan

**Kesimpulan kapasitas: belum cukup bukti untuk menyatakan kapasitas perangkat tidak cukup; snapshot justru menunjukkan kapasitas yang memadai.**

Dasar:

- RAM tersedia 2,22 GiB, jauh di atas ukuran model 409 MiB dan RSS server 372 MiB.
- Swap masih bebas 9,83 GiB; memang ada ~2,17 GiB swap terpakai, tetapi tidak ada bukti dari output bahwa swap tersebut aktif dipakai selama inferensi.
- 8 CPU tersedia dan `llama-server` memakai 8 thread; tidak ada proses non-llama menetap yang mendekati beban CPU tinggi pada snapshot.
- Suhu zona CPU 49,6–53,5 °C dan seluruh cooling state yang diperiksa 0; tidak ada indikasi throttling aktif pada saat pembacaan.
- Meskipun demikian, snapshot diambil **tanpa inferensi**, sehingga suhu, frekuensi CPU, dan kontensi slot saat beban nyata **tidak terukur**. Karena itu data ini belum cukup untuk menjelaskan variasi latensi G4.

Batasan utama: `%CPU` dari `ps` adalah rata-rata seumur proses; thermal zone `usb-conn-therm` tidak valid untuk CPU; dan tidak ada data frekuensi/ambang throttle. Dengan demikian, klaim “kapasitas tidak cukup” **tidak didukung** oleh output, tetapi klaim “kapasitas cukup sebagai penyebab latensi normal” juga belum bisa dibuktikan sepenuhnya.

## 7. Pertanyaan keputusan untuk owner

1. Apakah QA diizinkan mengambil snapshot CPU, frekuensi, thermal, dan cooling state **selama** G4/inferensi berjalan, tanpa mengubah kode?
2. Apakah QA diizinkan mencatat frekuensi CPU per core (`scaling_cur_freq`, `cpuinfo_max_freq`) dan status throttle selama run?
3. Apakah QA diizinkan mengulang pengukuran 60 detik saat idle dan saat inferensi untuk membandingkan baseline?
4. Apakah owner ingin menguji konfigurasi `-np`/`-t` yang berbeda? Ini memerlukan restart `llama-server`, jadi keputusannya ada pada owner.
5. Apakah QA diizinkan mengaitkan task ID di log server dengan timestamp run G4 secara otomatis pada sesi berikutnya?
6. Apakah `AAZ_TIMEOUT_SECONDS=60` dipertahankan untuk pengujian berikutnya, atau dikembalikan ke default setelah investigasi?

## 8. Risiko yang tersisa

- Tidak ada pengukuran saat inferensi; lonjakan suhu/CPU jangka pendek bisa terlewat.
- `ps %CPU` bukan utilisasi instan dan dapat menyesatkan.
- Sensor `usb-conn-therm` ekstrem dan `zeroc` bernilai 0; pemetaan sensor tidak sepenuhnya dapat dipercaya.
- Tidak ada pembacaan frekuensi CPU, governor, atau ambang throttle, sehingga “tidak throttling” hanya berlaku pada antarmuka cooling state yang dibaca.
- Swap terpakai ~2,17 GiB; dampaknya terhadap latensi belum diukur.
- Host dipakai bersama proses lain (`bun`/opencode); tidak ada isolasi CPU atau I/O.
- Log timing berasal dari task historis, bukan eksperimen terkontrol pada snapshot ini.
- Satu sampel 60 detik tidak mewakili variasi harian atau kondisi termal setelah beban lama.
- Laporan ini tidak mengubah timeout, konfigurasi server, atau file proyek lain.
