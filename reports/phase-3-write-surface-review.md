# Phase 3 — Write-Surface Review (A-03)

**Tanggal:** 2026-12-05
**Task:** `T-103` (supporting `T-101`, `T-102`, `T-105`)
**Target:** `TGT-WRITE-ALL`
**Status:** `REVIEW COMPLETE — REMEDIATION/CP NOT RUN`
**Project status:** `NOT_READY`; gates remain `OPEN`.

---

## 1. Tujuan

Meninjau jalur tulis yang masih relevan setelah Writer disambungkan ke default
`AgentRuntime`, lalu menetapkan scope remediasi dan tes yang tepat sebelum
mengeklaim Writer sebagai satu-satunya jalur tulis.

## 2. Batas Review

- Hanya inspeksi source dan governance di working copy.
- Tidak ada source code yang diubah dalam review ini.
- Tidak ada test, CP, provider, jaringan, MCP, instalasi, pilot, produksi, atau
  rollback yang dijalankan.
- Repo audit `~/agentic-ai-zero` berada di luar scope.

## 3. Bukti yang Ditinjau

- `runtime/tool_registry.py`
- `runtime/agent_runtime.py`
- `runtime/cli.py`
- `tools/filesystem.py`
- `agents/writer.py`
- `security/target_lock.py`
- `security/audit.py`
- `tests/test_writer_registry_integration.py`
- `tests/test_writer.py`
- `tests/test_target_lock.py`
- `tests/test_action_runtime.py`

## 4. Kondisi Default Runtime

`runtime/tool_registry.py:86-145` membangun default registry dengan
`read_file`, `write_file`, dan `list_directory`. `write_file` memanggil
`Writer.create`; Target ID diambil dari runtime Task ID. `edit_file` dan
`create_directory` tidak didaftarkan di default registry.

`runtime/agent_runtime.py:67-70` memakai registry default bila pemanggil tidak
menyediakan registry sendiri, serta memberikan audit logger kepada registry.

## 5. Jalur CLI

`runtime/cli.py:739-765` membuat `AgentRuntime` default untuk `/run`, dan
`MultiAgentOrchestrator` menggunakan runtime tersebut. Preview di
`runtime/cli.py:338-399` masih mengenali `edit_file`/`create_directory`, tetapi
tool tersebut tidak tersedia di default registry. Belum ada CP untuk
membuktikan jalur CLI menolak keduanya sampai eksekusi.

## 6. Temuan T-103-A — API edit masih ada

- **Jenis:** Confirmed code fact / potential risk
- **Severity:** High untuk klaim “semua jalur”
- **Lokasi:** `tools/filesystem.py:182-303`
- **Bukti:** `FileSystemTools.edit_file` membuat backup lalu mengganti target
  dengan `os.replace` di baris 300-302.
- **Risiko:** API ini tetap dapat menimpa file bila dipanggil langsung oleh
  kode lain, walaupun tidak didaftarkan ke default registry.
- **Remediasi usulan:** pastikan tidak ada caller aplikasi produksi; kemudian
  pindahkan operasi perubahan ke jalur yang secara governance disetujui atau
  tandai API sebagai internal/test-only. Jangan menghapus operasi sebelum
  seluruh caller dan konsekuensi backup diverifikasi.
- **Verifikasi usulan:** pencarian caller source + tes registry/CLI + CP-F.

## 7. Temuan T-103-B — Custom registry dapat mengganti boundary default

- **Jenis:** Confirmed code fact / potential integration risk
- **Severity:** High bila API dipakai di production
- **Lokasi:** `runtime/agent_runtime.py:36-45, 67-70`
- **Bukti:** konstruktor menerima `registry` dari pemanggil dan menggunakan
  objek tersebut sebagai pengganti `create_default_registry`.
- **Risiko:** registry kustom dapat mendaftarkan handler tulis lain yang tidak
  memakai Writer. Tes saat ini memang memakai registry kustom, sehingga
  menutup injeksi tanpa mode/kontrak terpisah dapat merusak testability.
- **Batas temuan:** pencarian `registry=` di source menunjukkan call site
  runtime yang ditemukan hanya berada di tes; CLI membuat runtime default.
  Ini mengurangi risiko pada entry point aplikasi saat ini, tetapi API tetap
  dapat dipakai pemanggil library lain.
- **Remediasi usulan:** tetapkan kontrak production/test untuk registry kustom
  dan validasi handler tulis sebelum runtime berjalan.
- **Verifikasi usulan:** tes bahwa registry production tidak dapat
  mendaftarkan/mengganti jalur tulis di luar Writer, serta regresi test doubles.

## 8. Temuan T-102-A — Target binding hanya proses-lokal

- **Jenis:** Confirmed code fact; dampak dibatasi fail-closed recovery
- **Severity:** Medium
- **Lokasi:** `security/target_lock.py:43-50`
- **Bukti:** binding disimpan dalam `_bindings` dictionary di memori; tidak ada
  persistence pada registry tersebut.
- **Risiko:** binding Task ID→path hilang setelah restart. Runtime saat ini
  memetakan task aktif ke `INTERRUPTED`/`RECOVERY_REQUIRED`, memulihkan
  prepared action tanpa argumen, dan tidak mengeksekusi action otomatis.
  Lock proses-lokal dapat diterima hanya selama fail-closed recovery berlaku.
- **Remediasi usulan:** pertahankan larangan resume action setelah restart;
  perlu durable binding jika kelak task yang sama boleh dilanjutkan.
- **Verifikasi usulan:** tes restart sintetis menolak replay task yang selesai.
  Crash-mid-write/recovery masih memerlukan tes khusus.

## 9. Temuan T-105-A — Audit Writer bersifat optional/fail-open

- **Jenis:** Confirmed code fact
- **Severity:** High untuk evidence integrity
- **Lokasi:** `agents/writer.py:115-148, 258-266`
- **Bukti:** bila audit tidak memiliki `record`, operasi kembali tanpa event
  (baris 124-127); exception audit ditelan (baris 145-148), sementara receipt
  tetap dikembalikan.
- **Risiko:** file dapat tercipta tanpa event audit yang sesuai. Menaikkan
  exception setelah file tercipta juga berisiko membuat pemanggil mengira
  tidak ada perubahan dan mencoba ulang.
- **Remediasi usulan:** desain hasil eksplisit untuk kondisi “file dibuat,
  audit gagal” dan kebijakan stop/recovery; jangan menambah rollback otomatis.
- **Verifikasi usulan:** mock audit yang gagal, pastikan status operasi tidak
  ambigu dan file tidak ditimpa/dihapus diam-diam.

## 10. Cakupan Internal State

Penyimpanan audit, persistence task, dan router state juga menulis file/db,
tetapi bukan jalur penulisan konten workspace oleh model. Perlu dipisahkan dari
T-103 agar kontrol Writer tidak secara tidak sengaja memutus fungsi internal.
Review ini tidak menilai seluruh modul router/state.

## 11. Tes yang Sudah Ada (hanya inspeksi)

- `tests/test_writer_registry_integration.py`: default tool exposure, Task ID
  binding, no-overwrite, approval/audit path.
- `tests/test_writer.py`: create-only, traversal, audit secrecy, lock release.
- `tests/test_target_lock.py`: binding dan substitution dalam satu proses.
- `tests/test_action_runtime.py`: approval path menggunakan registry mock.

**Status eksekusi dalam review ini:** `NOT_RUN`.

## 12. Tes Tambahan yang Diusulkan

1. Restart/recovery binding untuk Task ID yang sama.
2. Audit writer unavailable/fails, dengan hasil operasi yang tidak ambigu.
3. Default runtime dan CLI menolak `edit_file`/`create_directory` sebelum
   eksekusi.
4. Registry kustom tidak dapat menjadi jalur tulis production tanpa kontrak
   eksplisit.
5. Regresi approval, cancellation, no-overwrite, dan hash-chain terkait.

## 13. Fixture dan Isolasi

Semua tes yang membuat fixture harus memakai satu root yang disetujui secara
eksplisit, synthetic-only, offline, dan tanpa service/provider. Lokasi fixture,
daftar test ID, serta cleanup harus ditetapkan sebelum eksekusi. CP-F/H/L dan
TC tetap memerlukan otorisasi uji terpisah.

## 14. Gate dan Task

- `T-101/T-102/T-103/T-105`: tetap `IN_PROGRESS`.
- `G3/G5`: `OPEN — NOT_READY`.
- `CP-D/E/F/H/L`: belum dijalankan.
- `T-104`: process verifier ada, tetapi worker masih memakai UID dan akses
  filesystem yang sama; bukan sandbox.

## 15. Tidak Dilakukan

Tidak mengubah implementasi, policy, registry production, atau konfigurasi.
Tidak menjalankan tes/CP, tidak menghapus `edit_file`, tidak memodifikasi repo
audit, dan tidak menutup gate.

## 16. Rekomendasi / Keputusan Owner

Urutan aman:

1. Setujui desain untuk audit-failure semantics dan durable Target ID binding.
2. Otorisasi terbatas untuk perubahan offline pada `agents/writer.py`,
   `security/target_lock.py`, `runtime/agent_runtime.py`, dan
   `runtime/tool_registry.py`.
3. Otorisasi tes terarah dengan test ID dan fixture root yang disebutkan secara
   eksplisit pada §12-13.
4. Baru setelah hasil uji: jalankan CP-F/H/L terpisah dan pertahankan gate
   `OPEN` sampai Owner menilai bukti.

**Verdict review:** `NEEDS IMPROVEMENT`; bukan hasil Verifier dan bukan
penutupan gate.

---

## Addendum — Writer Audit-Failure Handling (2026-12-05)

Temuan §9 ditangani sebagian di `agents/writer.py`:

- Writer sekarang menolak inisialisasi tanpa audit recorder.
- `writer_file_create_intent` dicatat sebelum operasi create; jika event ini
  gagal, file belum dibuat.
- Jika pencatatan `writer_file_created` gagal setelah create, Writer
  mengembalikan error eksplisit bahwa file sudah dibuat. Tidak ada
  penghapusan/rollback otomatis.
- Uji target terbaru: `tests.test_writer_registry_integration`,
  `tests.test_writer`, `tests.test_target_lock`, `tests.test_action_runtime` —
  `31 PASS`.
- Regresi relevan tambahan: `tests.test_json_schema_integration`,
  `tests.test_json_schema_audit`, `tests.test_agent_loop`,
  `tests.test_process_verifier`, `tests.test_verifier_hash_chain` —
  `53 PASS`.
- Fixture diarahkan ke `/data/data/com.termux/files/usr/tmp/opencode` melalui
  `TMPDIR`; data seluruhnya sintetis dan tidak memakai provider/network.
- Perintah 31 tes:
  `TMPDIR=/data/data/com.termux/files/usr/tmp/opencode python -m unittest tests.test_writer_registry_integration tests.test_writer tests.test_target_lock tests.test_action_runtime`
- Perintah 53 tes:
  `TMPDIR=/data/data/com.termux/files/usr/tmp/opencode python -m unittest tests.test_json_schema_integration tests.test_json_schema_audit tests.test_agent_loop tests.test_process_verifier tests.test_verifier_hash_chain`
- Eksekusi awal perintah 30 tes berstatus `FAIL` karena blok assertion tes lock
  ditempatkan pada tes yang salah; setelah memperbaiki test placement, perintah
  yang sama lulus. Eksekusi terakhir setelah menambahkan cek hash-chain Writer
  kembali menghasilkan `31 PASS`.

Restart replay untuk task yang sudah selesai ditolak oleh runtime. Binding
Target ID masih proses-lokal, sehingga crash-mid-write dan registry kustom
tetap perlu tes. CP-D/E/F/H/L belum dijalankan.
