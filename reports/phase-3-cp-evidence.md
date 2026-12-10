# Phase 3 — Focused CP Evidence Run (D/E/F/H/L)

**Tanggal:** 2026-12-05
**Otorisasi:** Owner mengarahkan lanjut sesuai rekomendasi; scope dibatasi ke
CP-D/E/F/H/L offline dengan data sintetis.
**Status proyek:** `NOT_READY`
**Status gate:** G3/G5 tetap `OPEN`; laporan ini tidak menutup gate.

---

## 1. Tujuan

Menjalankan tes terarah yang menjadi bukti untuk CP-D/E/F/H/L dan menilai
acceptance criteria terhadap kode saat ini. Hasil unit test dan hasil CP
dipisahkan; unit test lulus tidak otomatis membuat CP/gate lulus.

## 2. Scope

Termasuk: Writer, Target ID Lock, default registry/runtime, ProcessVerifier,
hash chain, redaction.

Tidak termasuk: instalasi, jaringan/API, model/provider, MCP, service, pilot,
produksi, rollback, atau penutupan gate.

## 3. Fixture dan Isolasi

- `TMPDIR=/data/data/com.termux/files/usr/tmp/opencode`
- Semua input sintetis; `TemporaryDirectory` dibersihkan oleh tes.
- Tidak ada fixture yang sengaja diarahkan ke workspace/repo utama.
- Tidak mengakses secret, credential, personal config, provider, atau jaringan.

## 4. File/Komponen yang Diperiksa

- `agents/writer.py`
- `security/target_lock.py`
- `runtime/tool_registry.py`
- `runtime/agent_runtime.py`
- `tools/filesystem.py`
- `agents/process_verifier.py`
- `agents/verifier_worker.py`
- `agents/verifier.py`
- `security/audit.py`
- P-005, P-006, GATES.md

## 5. Perintah Uji 1 — CP-D/E/F (Writer/Lock/Runtime)

```text
TMPDIR=/data/data/com.termux/files/usr/tmp/opencode python -m unittest tests.test_writer_registry_integration tests.test_writer tests.test_target_lock tests.test_action_runtime
```

Hasil: `Ran 31 tests ... OK`.

## 6. Perintah Uji 2 — CP-H/L (Verifier/Audit)

```text
TMPDIR=/data/data/com.termux/files/usr/tmp/opencode python -m unittest tests.test_process_verifier tests.test_verifier_hash_chain tests.test_audit_hash_chain tests.test_audit_redaction
```

Hasil: `Ran 21 tests ... OK`.

## 7. CP-D — Writer CREATE-only (initial run)

**Status:** `FAIL` terhadap keseluruhan acceptance; beberapa kontrol komponennya lulus.

- Lulus bukti komponen: no-overwrite, whitespace ditolak, path traversal
  ditolak, audit wajib dan intent dicatat sebelum file dibuat.
- Gagal kriteria WI-01: Writer masih dipanggil langsung dalam proses
  AgentRuntime; belum merupakan service/process terpisah.
- Append/truncate/rename/delete tidak disediakan oleh default registry, tetapi
  belum ada CP-D procedure bernomor yang menguji semua tindakan tersebut.

## 8. CP-E — Target ID Lock

**Status:** `PASS` untuk perilaku lock yang diuji; bukan penutupan G3.

Bukti: target substitution, path mismatch, satu target aktif, Task ID yang
hilang, dan restart replay untuk task yang sudah selesai ditolak. Runtime
memulihkan task tidak pasti secara fail-closed. Lock tetap proses-lokal; crash
mid-write belum diuji sebagai CP.

## 9. CP-F — No-overwrite semua jalur (initial run)

**Status:** `FAIL`.

- Default registry tidak mendaftarkan `edit_file`/`create_directory`; uji
  registry membuktikan batas default tersebut.
- `tools/filesystem.py:182-303` tetap menyediakan `edit_file`, yang mengganti
  file dengan `os.replace` di baris 300-302.
- WI-04 meminta no-overwrite pada seluruh jalur; bukti saat ini belum memenuhi
  cakupan itu.

## 10. CP-H — Verifier independen

**Status:** `INCONCLUSIVE`.

- Bukti positif: Orchestrator memakai subprocess; worker menerima payload JSON
  minimal, environment credentials tidak diwariskan, dan tidak memiliki API
  `execute`/`approve`/`reject`.
- Batas: worker berjalan dengan UID dan akses filesystem yang sama. Tidak ada
  bukti OS-level yang mencegah write/shell bila worker mengalami bug atau
  kompromi. Karena itu independensi sebagai batas keamanan belum terbukti.

## 11. CP-L — Audit integrity

**Status:** `FAIL` terhadap acceptance lengkap; hash-chain/redaction/context
tests lulus pada fixture baru.

- Lulus bukti komponen: chain validasi, deteksi perubahan/penghapusan,
  correlation ID, dan redaction.
- VA-08 kini membentuk semua field pada setiap event; `NOT_APPLICABLE`
  menandai dimensi yang benar-benar tidak berlaku. Event Writer membawa nilai
  aktual untuk task/target/approval/evidence/agent.
- Format baru menyediakan `entry_hash` dan alias `hash`; keduanya diverifikasi.
- Tetap gagal VA-06/VA-10/VA-11: rotasi menghapus log tertua dan verifier
  menganggap event tertua yang tersisa sebagai anchor. Penghapusan seluruh
  prefix/seluruh generasi lama tidak terdeteksi tanpa anchor eksternal.
- Log legacy yang tidak punya correlation fields akan dinilai tidak valid oleh
  verifier baru. Log aplikasi yang ada tidak diperiksa atau dimigrasikan dalam
  scope ini.

## 12. Ringkasan Status CP pada Initial Run

| CP | Status bukti | Catatan |
|---|---|---|
| CP-D | `FAIL` (initial) | Writer belum service terpisah |
| CP-E | `PASS` | Hanya perilaku lock yang diuji; crash mid-write belum |
| CP-F | `FAIL` (initial) | `edit_file` masih dapat menimpa lewat API |
| CP-H | `INCONCLUSIVE` | Proses berbeda, tetapi tidak ada isolasi OS-level |
| CP-L | `FAIL` | Anchor eksternal/retention-integrity belum ada |

## 13. Dampak pada Task/Gate

- `T-101`: acceptance CP-D gagal.
- `T-102`: perilaku CP-E terarah lulus; G3 tetap menunggu CP-D/F.
- `T-103`: acceptance CP-F gagal.
- `T-104`: independensi proses parsial; CP-H belum konklusif.
- `T-105`: CP-L gagal pada kelengkapan correlation fields.
- G3/G5 tidak ditutup dan proyek tetap `NOT_READY`.

## 14. Risiko yang Belum Diuji

- Service boundary Writer dan denial write OS-level Verifier.
- Crash tepat setelah `writer_file_create_intent` dan sebelum/selama file write.
- Penghapusan seluruh file audit lama/rotasi dan pemulihan binding.
- Semua jalur panggilan registry kustom dalam deployment nyata.

## 15. Tidak Dilakukan

Tidak ada perubahan source, konfigurasi, instalasi, jaringan, MCP, pilot,
rollback, atau akses produksi selama run ini.

## 16. Rekomendasi

1. Pertahankan gate G3/G5 `OPEN` sampai Owner menilai bukti CP terbaru.
2. Lengkapi mandatory audit correlation fields dan sepakati nama field hash.
3. Tetapkan batas Verifier yang dapat membuktikan read-only; proses terpisah
   dengan UID sama belum cukup untuk klaim isolasi keamanan.

**Kesimpulan:** tes terarah yang dijalankan lulus, tetapi evaluasi acceptance
menemukan kegagalan dan ketidakpastian. Hentikan kemajuan gate pada batas ini;
tidak ada gate yang ditutup.

---

## Addendum — CP-F Remediation (2026-12-05)

`FileSystemTools.write_file`, `edit_file`, dan `create_directory` kini menolak
mutasi langsung; implementasi legacy overwrite telah dihapus. Default registry
tetap membuat file melalui Writer.

Perintah retest:

```text
TMPDIR=/data/data/com.termux/files/usr/tmp/opencode python -m unittest tests.test_filesystem tests.test_workspace_isolation tests.test_writer_registry_integration tests.test_writer tests.test_target_lock tests.test_action_runtime
```

Hasil: `Ran 47 tests ... OK`. Fixture temporary workspace diarahkan ke `TMPDIR`.
**CP-F kini `PASS` untuk API mutasi aplikasi yang ditinjau**; G3 tetap `OPEN`
karena Owner belum menerima gate evidence dan WI-10 audit correlation tetap
belum lulus.

## Addendum — CP-D Writer Process Service (2026-12-05)

Default registry kini memakai `ProcessWriter`; setiap create dikirim ke
`agents.writer_worker` melalui `subprocess.run` dengan request JSON terbatas,
environment minimum, tanpa shell/network. Parent memegang Target ID lock dan
mencatat audit intent/completion. Worker tetap satu UID dan bukan sandbox OS.

Perintah verifikasi setelah CP-D/F changes:

```text
TMPDIR=/data/data/com.termux/files/usr/tmp/opencode python -m unittest tests.test_filesystem tests.test_workspace_isolation tests.test_writer_registry_integration tests.test_writer tests.test_target_lock tests.test_action_runtime
```

Hasil: `Ran 47 tests ... OK`, termasuk create melalui worker process dan
penolakan mutasi langsung FileSystemTools.

**Status focused CP saat ini:** CP-D `PASS` (service process + CREATE-only),
CP-E `PASS` (lock behavior), CP-F `PASS` (mutator APIs disabled), CP-H
`INCONCLUSIVE` (worker UID/filesystem sama), CP-L `FAIL` (external anchor dan
retention-integrity belum dibuktikan). G3/G5 tetap `OPEN`.

SHA-256 implementasi CP-D/F terkini:

| File | SHA-256 |
|---|---|
| `agents/process_writer.py` | `80f563694a88c07b27c12bfb1e85fa00996ae07335c10c540da15930850acd64` |
| `agents/writer_worker.py` | `30c9ab2bf1a465fa504448d1cf8ef196bdecef3c20bcd50ef378614ccc6426ea` |
| `runtime/tool_registry.py` | `c9169bd85330dfe60b3b1bacbcb96bcbd8d8065a445009ac0af4fe95d52c09de` |
| `runtime/agent_runtime.py` | `8d9bf3bc095f7cac789ff4c8f7f13018cf3109d4861e34dadd060c2223c1e07e` |
| `tools/filesystem.py` | `6b19cf10817546477ee85e54421d02abd6e61ba2b8b6ce401b70e7523d53932d` |
| `tests/test_filesystem.py` | `8d9cef282f0dae36ce050ba258e7996fd1c152016fee79208f4e91676fcd9bca` |
| `tests/test_workspace_isolation.py` | `41f3602833e3bcdd43e2f3edfbee4f0898c710322c4dc65e02529635c63677ce` |
| `tests/test_writer_registry_integration.py` | `45a45a93617d2b873389ba0441eda43d159525afb50f97b2ad01c2f68f80740d` |
| `security/audit.py` | `8411863fc95cd2f33c9431c3628b0cadcdc30b54b2d6d7f6a3d1b89d97947d21` |
| `tests/test_audit_hash_chain.py` | `38fc4b2338b0d3e831458e554000058ae1fce7b5e27fdee6e4e8ce64691051ba` |
| `tests/test_audit_retention.py` | `48593d8f401852db31585cbcc013ad06bae82fab78d50e1205ac18dc739ed658` |

Regresi tambahan setelah integrasi worker:

```text
TMPDIR=/data/data/com.termux/files/usr/tmp/opencode python -m unittest tests.test_json_schema_integration tests.test_json_schema_audit tests.test_agent_loop tests.test_process_verifier tests.test_verifier_hash_chain tests.test_audit_hash_chain tests.test_audit_redaction
```

Hasil: `Ran 66 tests ... OK`.

## Addendum — CP-L Correlation Schema (2026-12-05)

`security/audit.py` kini selalu menulis top-level
`task_id/target_id/approval_id/evidence_id/gate_id/agent_id`; nilai yang tidak
berlaku ditandai `NOT_APPLICABLE`, bukan dihilangkan. Writer service mencatat
approval ID aktual, evidence ID unik, dan `agent_id=writer_service`.
`entry_hash` ditambahkan sebagai alias digest dan diverifikasi bersama `hash`.

Focused validation:

```text
TMPDIR=/data/data/com.termux/files/usr/tmp/opencode python -m unittest tests.test_audit_hash_chain tests.test_audit_redaction tests.test_writer_registry_integration tests.test_writer tests.test_verifier_hash_chain tests.test_process_verifier tests.test_json_schema_integration tests.test_json_schema_audit tests.test_action_runtime tests.test_agent_loop
TMPDIR=/data/data/com.termux/files/usr/tmp/opencode python -m unittest tests.test_audit_retention
TMPDIR=/data/data/com.termux/files/usr/tmp/opencode python -m unittest tests.test_multi_agent_security tests.test_multi_agent_e2e tests.test_audit_retention
```

Hasil masing-masing: `91 PASS`, `7 PASS`, dan `25 PASS` (total 123 tes pada
run terarah yang tidak tumpang tindih).

CP-L tetap `FAIL`/belum siap karena rotasi dapat menghapus log tertua dan tidak
ada anchor eksternal/tanda tangan untuk mendeteksi penghapusan seluruh prefix
atau generasi log. Log legacy juga tidak otomatis dimigrasikan; tidak ada log
aplikasi yang diperiksa dalam task ini. G5 tetap `OPEN`.
Intake artifacts: `decisions/AUDIT_ANCHOR_INTAKE.md`. Owner memilih untuk
menyediakan payload offline, tetapi artifact belum diterima atau diverifikasi.

### Retest Terarah Terbaru

Perintah:

```text
TMPDIR=/data/data/com.termux/files/usr/tmp/opencode python -m unittest tests.test_writer_registry_integration tests.test_writer tests.test_target_lock tests.test_action_runtime tests.test_filesystem tests.test_workspace_isolation tests.test_audit_hash_chain tests.test_audit_redaction tests.test_audit_retention tests.test_process_verifier tests.test_verifier_hash_chain tests.test_multi_agent_security tests.test_multi_agent_e2e tests.test_json_schema_integration tests.test_json_schema_audit tests.test_agent_loop
```

Hasil: `Ran 139 tests ... OK`. Tes membuktikan schema context fields, alias
`entry_hash`, Writer approval/evidence correlation, redaction, dan regresi
yang dipilih; tidak membuktikan anchor eksternal/immutability storage.

## Addendum — Owner-Signed Offline Anchor Preparation (2026-12-06)

Owner memilih anchor offline yang akan ditandatangani Owner. Ditambahkan
`security/audit_anchor.py` untuk memvalidasi chain dan membentuk payload minimal
(`log_id`, event count, tail sequence, `entry_hash`, previous anchor hash,
timestamp). Payload tidak memuat event details, key, atau signature.

Perintah tes sintetis:

```text
TMPDIR=/data/data/com.termux/files/usr/tmp/opencode python -m unittest tests.test_audit_anchor tests.test_audit_hash_chain tests.test_verifier_hash_chain tests.test_audit_retention
```

Hasil terbaru: `Ran 25 tests ... OK`. **Belum ada anchor aplikasi yang dibuat atau
ditandatangani**: audit aplikasi tidak dibaca, private key tidak diakses, dan
anchor belum disimpan di luar working copy. CP-L/G5 tetap `FAIL/OPEN` sampai
Owner menandatangani payload nyata dan metode verifikasi tanda tangan serta
retensi independen disetujui. Read-only segment loader hanya diuji pada log
sintetis dalam fixture temporary; tidak ada log aplikasi yang dibuka.

- SHA-256 `security/audit_anchor.py`:
  `3d7a756b981ea562ec7711f69ef20866fa344b6a272626f8188a4ad774d6a6c3`.
- SHA-256 `tests/test_audit_anchor.py`:
  `d4e0bc8d13cf0db2f5f33c18b9e7d6a3c3f44e58945141fe42beda5c14730a0b`.
