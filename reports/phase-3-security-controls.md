# Phase 3 — Security Controls Report

**Tanggal:** 2026-12-05
**Status Phase 3:** `IN_PROGRESS — IMPLEMENTASI + UJI UNIT SELESAI; CP BELUM DIJALANKAN`
**Status proyek:** `NOT_READY`
**Penutupan gate:** `OWNER ONLY` — laporan ini tidak menutup gate apa pun.

---

## 1. Phase ID

Phase 3 — Write Integrity, Verifier, dan Audit Integrity
(`T-101`, `T-102`, `T-105`, dan bagian `T-104`).

## 2. Tujuan

Menerapkan kontrol keamanan minimum yang diminta governance:

- Writer terpisah, CREATE-only, atomic, tanpa overwrite.
- Target ID Lock untuk mencegah target substitution.
- Path safety dan pengurangan TOCTOU pada operasi tulis.
- Verifier independen read-only yang hanya melaporkan status.
- Audit append-only dengan hash chain, correlation ID, dan redaksi.

## 3. Kondisi Awal

- Belum ada modul Writer maupun Target ID Lock.
- Belum ada hash chain atau correlation ID pada audit.
- `AuditLogger` sudah memiliki redaksi dan rotasi bernomor.
- `WorkspaceGuard` dan `FileSystemTools` sudah menerapkan CREATE-only pada
  `write_file`, `O_NOFOLLOW`, dan verifikasi file descriptor.
- `Verifier` sudah read-only, tetapi belum memeriksa integritas hash chain.

## 4. Pekerjaan yang Dilakukan

1. Menambahkan `security/target_lock.py`:
   - satu target aktif per operasi;
   - binding `target_id` → path kanonik;
   - penolakan target substitution dan perubahan path;
   - context manager `hold()` dengan release aman.
2. Menambahkan `agents/writer.py`:
   - Writer terpisah dari Executor/Agent Loop;
   - CREATE-only via `O_EXCL`;
   - atomic no-overwrite + `fsync`;
   - verifikasi descriptor workspace;
   - penolakan isi kosong/whitespace;
   - penghapusan berkas parsial saat gagal;
   - audit tanpa isi berkas.
3. Memperluas `security/audit.py`:
   - hash chain SHA-256 dengan `prev_hash` dan `sequence`;
   - `correlation_id` wajib dan komponen `correlation` opsional;
   - `verify_chain()` / `verify_event_chain()` untuk deteksi modifikasi,
   - pemutusan rantai, dan baris rusak;
   - rantai tetap berlanjut setelah restart dan rotasi.
4. Memperluas `agents/verifier.py`:
   - tetap read-only dan tanpa surface eksekusi;
   - menolak bukti bila hash chain audit tidak valid (`INCONCLUSIVE`).
5. Menambahkan uji unit untuk seluruh kontrol di atas.

## 5. File yang Diperiksa

- `security/path_guard.py`
- `security/audit.py`
- `security/redaction.py`
- `security/target_lock.py`
- `tools/filesystem.py`
- `agents/verifier.py`
- `agents/models.py`
- `tests/test_audit_redaction.py`
- `tests/test_audit_retention.py`
- `tests/test_multi_agent_security.py`
- `tests/test_workspace_isolation.py`
- `tests/test_path_guard.py`

## 6. File yang Dibuat atau Diubah

Dibuat:

| File | Baris | SHA-256 |
|---|---|---|
| `security/target_lock.py` | 209 | `77c504c124600e79bb3c74a6bcc111855edcd305a2768d2a63e40b9bb79e8c4d` |
| `agents/writer.py` | 266 | `9ce8a24088281e4710b9d7d1d59cc39bf8988231c0223b8d41ed6c6e2b430584` |
| `tests/test_target_lock.py` | 75 | `3fd393b1e13fad1ccd7507961ea0c9de3e4d2c2795e1248114ac7665f75c17e4` |
| `tests/test_writer.py` | 93 | `e0c03044ac0a702481db2946ecca6c2eef5436c9e4ad98222a2b1734587ab935` |
| `tests/test_audit_hash_chain.py` | 121 | `bf5c4a2836119349eaf7411d16f7d5665926623a74191b41fb2fba16682ab580` |
| `tests/test_verifier_hash_chain.py` | 71 | `d14f2980c4518568980008bf22edfc86c2b5bf555cdcb2c3fa11fd80f1140b6c` |

Diubah:

| File | Baris | SHA-256 |
|---|---|---|
| `security/audit.py` | 452 | `cdda4c103377769ed2650165e25c61adacb1e10a5af4645d1551f29e7191ac75` |
| `agents/verifier.py` | 138 | `c071a02ab7a4fb1df6786103ed93f47ab13dabfabd003dc1c65de804330fae6a` |

Tidak diubah:

- `~/agentic-ai-zero` (repositori audit, `HEAD 97cd294`, 120 entri status).

## 7. Kontrak Kontrol Keamanan

### Writer

- Hanya menerima `target_id`, path, dan konten yang sudah diputuskan komponen
  lain; tidak menerima instruksi model.
- Menolak path di luar workspace, symlink keluar, isi kosong, dan target yang
  sudah ada.
- Tidak pernah menimpa; kegagalan menghapus berkas parsial yang dibuatnya.
- Mencatat `writer_file_created` tanpa isi berkas.

### Target ID Lock

- `acquire()` mengikat satu `target_id` ke satu path kanonik.
- `check()` menolak jika tidak ada lock aktif, ID berbeda, atau path berubah.
- `release()` menolak target/path yang tidak cocok.
- `hold()` selalu melepas lock pada jalur normal maupun exception.

### Audit

- Setiap entri memiliki `sequence`, `prev_hash`, `hash`, dan
  `correlation_id`.
- `hash = SHA-256(canonical(entry tanpa field hash))`.
- Entri pertama memakai `prev_hash = GENESIS_HASH` (`"0" * 64`).
- `verify_chain()` melaporkan hash tidak cocok, rantai terputus, dan baris
  rusak tanpa mengubah log.
- Redaksi tetap berlaku untuk `details` dan `correlation`.

### Verifier

- Tidak memiliki `runtime`, `execute`, `approve`, atau `reject`.
- Hanya mengembalikan `PASS`, `FAIL`, `INCONCLUSIVE`, atau `NOT_RUN`.
- Bila hash chain tidak valid, status `INCONCLUSIVE` dan bukti tidak dipakai.

## 8. Test Results

| Modul | Hasil |
|---|---|
| `tests/test_target_lock.py` | `PASS` — 7 tes |
| `tests/test_writer.py` | `PASS` — 7 tes |
| `tests/test_audit_hash_chain.py` | `PASS` — 7 tes |
| `tests/test_verifier_hash_chain.py` | `PASS` — 2 tes |
| `tests/test_audit_redaction.py` | `PASS` — 6 tes |
| `tests/test_audit_retention.py` | `PASS` — 7 tes |
| Regresi runtime/keamanan terpilih | `PASS` — 201 tes |
| Regresi CLI/provider terpilih | `PASS` — 46 tes |

Total uji baru Phase 3: 23 `PASS`.
Total uji relevan yang dijalankan ulang: 283 `PASS` (23 baru + 201 regresi
runtime/keamanan + 46 regresi CLI/provider + 13 uji audit lama).

Perintah dijalankan offline dengan `TMPDIR` yang disetujui; tanpa jaringan,
tanpa layanan, tanpa secret.

## 9. Bukti Eksekusi

- Target lock: substitution, lock ganda, path mismatch, dan release context
  manager teruji.
- Writer: file baru + receipt SHA-256, no-overwrite, target substitution,
  traversal, whitespace, audit tanpa isi, dan release lock pada sukses/gagal.
- Audit: rantai valid, deteksi modifikasi, deteksi penghapusan tengah,
  kelanjutan setelah restart, kelanjutan setelah rotasi, correlation ID,
  redaksi correlation.
- Verifier: rantai valid dapat `PASS`; rantai dimodifikasi menjadi
  `INCONCLUSIVE` tanpa mengubah event.
- Regresi: 201 tes runtime/keamanan dan 46 tes CLI/provider `OK`.

## 10. Keputusan yang Dibutuhkan

1. Ratifikasi P-005/P-006 dan G3/G5 telah dilakukan 2026-12-05; keputusan
   tersisa adalah D-01–D-12.
2. Keputusan apakah Writer dijadikan satu-satunya jalur tulis produksi atau
   tetap berdampingan dengan `FileSystemTools` sampai CP-D/E/F dijalankan.
3. Otorisasi eksekusi CP-D, CP-E, CP-F, CP-H, CP-L.
4. Otorisasi lingkungan uji terisolasi untuk CP yang membutuhkannya.

## 11. Risiko

| ID | Risiko | Severity | Status |
|---|---|---|---|
| R3-01 | Writer belum dijadikan satu-satunya jalur tulis produksi | Medium | Terbuka; butuh keputusan Owner |
| R3-02 | `edit_file` memang menimpa secara sengaja (dengan backup + TOCTOU recheck) | Medium | Perlu keputusan apakah tetap diizinkan |
| R3-03 | Hash chain tidak mencegah penghapusan seluruh file log | High | Perlu anchor eksternal/Owner |
| R3-04 | Worker Verifier proses terpisah tetapi UID/akses filesystem sama | High | Belum ada sandbox OS; CP-H belum dijalankan |
| R3-05 | CP-D/E/F/H/L belum dijalankan | High | Gate tetap open |
| R3-06 | Correlation ID belum dipropagasikan otomatis ke seluruh komponen | Medium | Perlu integrasi bertahap |

## 12. Blocker

| ID | Blocker | Status |
|---|---|---|
| B-02 | Writer/Target ID Lock tidak ada | `PARTIAL — komponen ada; CP belum` |
| B-05 | Executor belum terisolasi | `OPEN` |
| B-10 | Governance: P/G sudah diratifikasi; D-01–D-12 belum diputuskan | `PARTIAL` |
| B-11 | Isolasi Verifier OS-level belum ada | `OPEN` |

## 13. Gate Status

| Gate | Status |
|---|---|
| G3 Write Integrity | `OPEN — NOT_READY` (implementasi ada; CP-D/E/F belum) |
| G4 Path Safety | `OPEN — NOT_READY` (unit test path lulus; CP-G belum) |
| G5 Verifier & Audit | `OPEN — NOT_READY` (hash chain ada; CP-H/L belum) |
| G0–G2, G6–G7 | `OPEN — NOT_READY` |

Tidak ada gate ditutup. Penutupan: `OWNER ONLY`.

## 14. Perubahan yang Tidak Dilakukan / Batasan

- Tidak mengubah repositori audit `~/agentic-ai-zero`.
- Tidak melakukan instalasi, akses jaringan/API, aktivasi MCP, pilot, atau
  rollback.
- Tidak menampilkan atau menyalin secret.
- Tidak mengubah policy approval atau membuat jalur bypass.
- Tidak mengklaim CP/gate telah lulus.

## 15. Rekomendasi Fase Berikutnya

1. Telusuri dan migrasikan jalur tulis lain (termasuk `FileSystemTools` dan
   CLI) sebelum mengklaim Writer sebagai satu-satunya jalur tulis aplikasi.
2. Jalankan CP-D/E/F/H/L setelah otorisasi uji.
3. Jalankan CP-H untuk membuktikan pemisahan proses/konteks; jangan mengklaim
   isolasi OS-level atau menutup G5 tanpa batas proses yang disetujui.
4. Tambahkan anchor hash chain eksternal (mis. manifest bertanda tangan)
   agar penghapusan seluruh log dapat dideteksi.
5. Lanjut ke Phase 5 (path safety & isolasi Executor) hanya setelah keputusan
   Owner; jangan menutup G4 tanpa bukti sandbox.

## 16. Kesimpulan

Kontrol Phase 3 telah **diimplementasikan dan diuji unit**, tetapi **belum**
menutup gate. Status proyek tetap `NOT_READY`. Bukti yang ada adalah kode +
hasil uji offline, bukan penerimaan operasional.

---

## Lampiran A — Ringkasan Uji

| Kelompok | Jumlah | Status |
|---|---|---|
| Uji baru Phase 3 | 23 | `PASS` |
| Regresi runtime/keamanan | 201 | `PASS` |
| Regresi CLI/provider | 46 | `PASS` |
| Uji audit lama (redaksi + retensi) | 13 | `PASS` |
| Total | 283 | `PASS` |

Catatan: 23 uji baru adalah target lock (7), Writer (7), hash chain (7), dan
Verifier hash chain (2). Tidak ada uji yang gagal.

## Lampiran B — Pemetaan Gate

| Gate | Komponen | Bukti | Status |
|---|---|---|---|
| G3 | Writer, Target lock, no-overwrite | 14 tes baru | `OPEN` |
| G4 | Path guard + Writer | Uji path/traversal | `OPEN` |
| G5 | Hash chain, correlation, Verifier | 9 tes baru + regresi audit | `OPEN` |

---

## Addendum — Integrasi Writer ke Default Runtime (2026-12-05)

### Perubahan

- `runtime/tool_registry.py`: tool `write_file` pada default registry sekarang
  memanggil `agents.process_writer.ProcessWriter`; Task ID runtime dipakai
  sebagai Target ID.
- `agents.process_writer.py` mengirim operasi create ke worker subprocess
  terbatas melalui stdin/stdout; parent memegang lock dan menulis audit intent/
  completion.
- `agents.writer_worker.py` hanya menerima operasi create dan menggunakan
  `WorkspaceGuard`/`O_EXCL` melalui Writer.
- Default registry tidak lagi mendaftarkan `edit_file` atau `create_directory`.
- `runtime/agent_runtime.py`: audit logger dibuat sebelum registry agar event
  `writer_file_created` masuk ke audit runtime; Task ID diteruskan sebagai
  konteks internal registry, bukan argumen model.
- File baru: `tests/test_writer_registry_integration.py`.
- SHA-256 `runtime/tool_registry.py`:
  `38233408197ad02b098b6eac70e509fad2c748e210e45d040b1037e67d97ad6c`.
- SHA-256 `runtime/agent_runtime.py`:
  `b76e12d1888ee60caa416abdf7f05a11b723c2062d990385da5d6ed4035903d8`.
- SHA-256 `tests/test_writer_registry_integration.py` (revisi awal, historis):
  `f592c9d963f7ca7f4509a813ae80a5f44a85dd7ac1d90a6e7465786e4c5ae478`.
- SHA-256 `agents/writer.py` after audit-failure handling:
  `c686e0b0efa4d03dba468270e767bff31c81c287052f208ef69515ef4c9c3cb9`.
- SHA-256 `tests/test_writer.py`:
  `9b31450c58989f07ae384406ce3524c64cda2aae61ab87c54e824ee94e014006`.
- SHA-256 `tests/test_writer_registry_integration.py`:
  `d0f436e5021df60f7eab9ee82f4391a5ede066bd6b94fa939b3ba90c3c35caa6`.
- `agents/process_verifier.py` adds a subprocess client; `agents/verifier_worker.py`
  validates a bounded JSON protocol and invokes only the read-only Verifier.
- `agents/orchestrator.py` now selects `ProcessVerifier` by default, while
  still allowing a test double to be injected.
- `agents/verifier.py` now fails closed when audit hashes are missing.
- New/updated tests: `tests/test_process_verifier.py`,
  `tests/test_verifier_hash_chain.py`.
- `agents/writer.py` now requires an audit recorder, records
  `writer_file_create_intent` before creating a target, and records
  `writer_file_created` after success. If completion audit fails, it reports
  that the file already exists; it does not delete or roll back the file.
- `tools/filesystem.py` now rejects direct `write_file`, `edit_file`, and
  `create_directory` calls; the old `os.replace` edit implementation is removed.

### Bukti uji

Perintah:

```text
TMPDIR=/data/data/com.termux/files/usr/tmp/opencode python -m unittest tests.test_writer_registry_integration tests.test_writer tests.test_target_lock tests.test_action_runtime
```

Hasil historis sebelum fail-closed audit: `Ran 27 tests ... OK`.

Uji membuktikan default registry hanya mengekspos Writer untuk pembuatan file,
Task ID terikat ke satu Target ID/path, approval AgentRuntime tetap wajib,
konten tidak dicatat ke audit, dan file yang telah ada tidak ditimpa.

### Batasan dan status

- Jalur default `AgentRuntime`/`ToolRegistry` memakai ProcessWriter; metode
  `FileSystemTools` mutasi tetap ada sebagai API yang menolak operasi.
- Default Orchestrator memakai worker Verifier pada proses terpisah. Worker
  menerima payload bukti terpilih via stdin dan environment bersih. Ini bukan
  sandbox: proses anak tetap memiliki UID dan akses filesystem yang sama.
- Rantai hash yang hilang maupun rusak kini menghasilkan `INCONCLUSIVE`.
- Retest CP-D/F: 47 `PASS` pada filesystem/Writer/registry/lock/action runtime.
- Regresi relevan setelah ProcessWriter: 66 `PASS` pada AgentLoop/JSON-schema/
  ProcessVerifier/hash-chain/redaction.
- Run gabungan terbaru setelah mandatory context schema:
  `139 PASS` pada Writer/filesystem/lock/runtime, AgentLoop/JSON-schema,
  ProcessVerifier, hash-chain/redaction, dan retention.
- CP evidence run dan remediation tercatat di
  `reports/phase-3-cp-evidence.md`: D/E/F focused `PASS`, L `FAIL` karena
  anchor retensi/legacy-log integrity, H `INCONCLUSIVE`; gate tetap `OPEN`.
- SHA-256 `agents/process_verifier.py`:
  `8622044c024408b73c6caf9a0473b28908ec9dcaa7429c303f823605b1df88f5`.
- SHA-256 `agents/process_writer.py`:
  `350b50e6c3366f55f5db07b55b88626ef175caa0ca6b82ccf3ab7889403aa195`.
- SHA-256 `agents/writer_worker.py`:
  `f6e6035380a9b85b7a659e67157f185e2f622ea2e515e77b14a2d81de870d709`.
- SHA-256 `tools/filesystem.py` setelah mutasi langsung dinonaktifkan:
  `6b19cf10817546477ee85e54421d02abd6e61ba2b8b6ce401b70e7523d53932d`.
- SHA-256 `tests/test_filesystem.py`:
  `8d9cef282f0dae36ce050ba258e7996fd1c152016fee79208f4e91676fcd9bca`.
- SHA-256 `tests/test_workspace_isolation.py`:
  `41f3602833e3bcdd43e2f3edfbee4f0898c710322c4dc65e02529635c63677ce`.
- SHA-256 `agents/verifier_worker.py`:
  `68ba11de09dd56a2eb682f7d692b758ecdbbd5bb419c441d945cc1241714362f`.
- SHA-256 `agents/orchestrator.py`:
  `cb8e81c3487e75aee78990256dedb2bff40acca9e2206306a377337d4f0a079a`.
- SHA-256 `agents/verifier.py`:
  `0e8c459b49aeefc4db0e5545a8d5427b8bb11a31739eddb84c6118efeba448d1`.
- SHA-256 `tests/test_process_verifier.py`:
  `d53305d59ee044a260b472170366c7e5ea031ddf8aba784cf01356bf48711c7e`.
- SHA-256 `tests/test_verifier_hash_chain.py`:
  `7d1000e54317cddac36037f431997bf2b640bcbff764b5edd4900ba0e8dc01f4`.
- Acceptance evidence CP-D/E/F/H/L diringkas di
  `reports/phase-3-cp-evidence.md`; gate G3/G5 tetap `OPEN`.
- Tidak ada provider, jaringan, MCP, instalasi, pilot, produksi, atau rollback.
