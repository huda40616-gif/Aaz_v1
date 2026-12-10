# F11 — Pengujian

Dokumen ini mencatat strategi, perintah, hasil, dan batasan pengujian F11.
Seluruh angka berasal dari eksekusi suite yang tercatat di
`outputs/f11-test-run.log`.

## 1. Perintah utama

```bash
cd /data/data/com.termux/files/home/agentic-ai-zero
python -B -m unittest discover -s tests -v
```

Hasil terakhir:

- Total: **285 tests**
- PASS: **285**
- FAIL: **0**
- ERROR: **0**
- Durasi: ±4,16 detik
- Status suite: **OK**

Tidak ada tes yang dihapus atau ditandai skip untuk membuat suite lulus.
Tidak ada klaim PASS untuk pengujian yang belum dijalankan.

## 2. Baseline dan pertumbuhan

- Baseline F9/F10: 219 PASS.
- Tes F11 baru: 66.
- Total sekarang: 285 PASS.

Rincian modul:

| Modul | Tes |
|---|---:|
| `test_action_runtime` | 9 |
| `test_agent_contracts` | 9 |
| `test_agent_llm` | 1 |
| `test_agent_loop` | 10 |
| `test_audit_redaction` | 6 |
| `test_audit_retention` | 7 |
| `test_cancellation` | 12 |
| `test_cli` | 15 |
| `test_cli_multi` | 6 |
| `test_decision_parser` | 13 |
| `test_executor` | 7 |
| `test_filesystem` | 6 |
| `test_json_parser` | 14 |
| `test_local_inference` | 9 |
| `test_local_llm` | 16 |
| `test_multi_agent_e2e` | 9 |
| `test_multi_agent_security` | 9 |
| `test_orchestrator` | 18 |
| `test_path_guard` | 4 |
| `test_persistence` | 17 |
| `test_planner` | 14 |
| `test_policy` | 17 |
| `test_policy_integration` | 10 |
| `test_provider_integration` | 6 |
| `test_researcher` | 6 |
| `test_researcher_security` | 11 |
| `test_task_manager` | 6 |
| `test_task_memory` | 8 |
| `test_workspace_isolation` | 10 |

## 3. Pemetaan F11

### F11.1 — Isolasi path workspace

Berkas: `tests/test_workspace_isolation.py`, `tests/test_filesystem.py`.

Cakupan:

- path relatif normal;
- traversal `..`;
- path absolut di luar workspace;
- symlink file dan direktori keluar workspace;
- karakter/Unicode dalam nama file;
- file tidak ditemukan;
- TOCTOU pada `edit_file`;
- akses direktori sensitif melalui symlink;
- `write_file` tidak menimpa file.

Status: **PASS**.

### F11.2 — Timeout dan pembatalan tool

Berkas: `tests/test_cancellation.py`, `tests/test_executor.py`.

Cakupan:

- state token `active/requested/acknowledged/failed/completed`;
- deadline memicu pembatalan kooperatif;
- tool non-kooperatif menghasilkan `cancellation_pending`;
- pembatalan sebelum tool berjalan;
- pembatalan saat tool kooperatif berjalan;
- pembatalan setelah tool selesai tidak mengubah hasil;
- timeout sebelum operasi;
- beberapa operasi berhenti setelah pembatalan;
- cancel saat menunggu approval;
- cancel Orchestrator saat dependency chain;
- tool lambat: status sementara tidak mengklaim berhenti.

Status: **PASS** dengan batasan kooperatif.

### F11.3 — Persistensi task dan approval

Berkas: `tests/test_persistence.py`.

Cakupan:

- izin database `0600`;
- task terminal dipulihkan;
- `running` → `interrupted`;
- `planning`/`waiting_approval` → `recovery_required`;
- task `pending` dipulihkan tetapi tidak dieksekusi;
- status rusak → `recovery_required`;
- transisi tidak valid tidak dipersistenkan;
- approval pending bertahan restart;
- approval approved-unused menjadi expired;
- approval consumed tidak dapat dipakai ulang;
- approval rejected bertahan;
- approval kedaluwarsa ditolak;
- argumen berubah setelah approval ditolak;
- database rusak gagal tertutup.

Status: **PASS**.

### F11.4 — Perlindungan data Researcher

Berkas: `tests/test_researcher_security.py`, `tests/test_researcher.py`.

Cakupan:

- allowlist subtree;
- sumber di luar allowlist ditolak;
- konten kredensial dilewati;
- token berentropi tinggi tidak dikutip;
- nama sensitif (`credentials.json`, `*.key`, `id_rsa`, `.env.local`)
  ditolak;
- direktori sensitif tidak dipindai;
- symlink keluar ditolak;
- batas ukuran sumber;
- batas konfigurasi tidak valid;
- pertanyaan berkredensial tidak menjadi token pencarian;
- tidak ada kemampuan tulis/shell;
- prompt injection tetap data, bukan eksekusi.

Status: **PASS** dengan batasan heuristik deteksi.

### F11.5 — Inference lokal dan benchmark RAM

Berkas: `tests/test_local_inference.py`, `tests/test_local_llm.py`.

Cakupan unit/mock:

- endpoint loopback numerik diterima;
- IP non-loopback ditolak;
- hostname `localhost` ditolak;
- HTTPS, userinfo, query, fragment, path asing, dan port tidak valid
  ditolak;
- integritas ukuran model;
- integritas SHA256 model.

Cakupan nyata:

- `llama-server` dijalankan pada `127.0.0.1:8080`;
- context 2048, 4 thread;
- 3 request sintetis;
- RSS dan RAM tersedia diukur;
- server dihentikan dan port diverifikasi menolak koneksi.

Status: **PASS**.

### F11.6 — Regresi

Seluruh 219 tes baseline tetap lulus. Tidak ada tes yang dihapus. Suite
lengkap 285 PASS.

Status: **PASS**.

### F11.7 — Audit keamanan

Audit read-only dilakukan setelah implementasi. Temuan dan risiko sisa
tercatat di `outputs/laporan-f11-final-security-audit.md`.

Status: **PASS WITH WARNINGS** (tidak ada temuan Critical/High yang
terbuka; risiko sisa Medium/Low terdokumentasi).

## 4. Bukti benchmark

Sumber: `outputs/f11-local-inference-raw.json`.

| Metrik | Nilai |
|---|---|
| Model | `qwen2.5-0.5b-instruct-q4_0.gguf` |
| Ukuran | 428.730.208 byte |
| SHA256 | `7671c0c304e6ce5a7fc577bcb12aba01e2c155cc2efd29b2213c95b18edaf6ed` |
| Host/port | `127.0.0.1:8080` |
| Context | 2048 |
| Thread | 4 |
| Startup | 12,746 detik |
| Latensi request | 0,867 / 0,387 / 0,377 detik |
| Completion token | 9 |
| Prompt token | 44 |
| RSS setelah start | 691.096 kB |
| RSS setelah request | 696.544 kB |
| RAM tersedia sebelum | 3.176.004 kB |
| RAM tersedia setelah start | 2.858.020 kB |
| Exit code server | 0 |
| Port menolak setelah stop | Ya |

Tidak ada server atau proses `llama-server` yang tersisa setelah pengujian.

## 5. Uji yang tidak dijalankan

- Fuzzing path/parser.
- Uji multi-proses pada database yang sama.
- Soak test durasi panjang.
- Audit pihak ketiga.
- Pengujian endpoint non-loopback (sengaja dilarang).
- Verifikasi sandbox Android dari sisi OS.
- Pengujian pada perangkat dengan RAM berbeda.

Uji tersebut berstatus **NOT_RUN** dan tidak dihitung sebagai PASS.

## 6. Kesimpulan pengujian

Suite lengkap lulus dengan 285 PASS. F11.1–F11.6 memiliki bukti eksekusi.
F11.7 memiliki audit dengan risiko sisa yang terdokumentasi. Tidak ada
klaim bahwa pembatalan menghentikan paksa thread, bahwa TOCTOU sepenuhnya
hilang, atau bahwa audit keamanan pihak ketiga telah dilakukan.
