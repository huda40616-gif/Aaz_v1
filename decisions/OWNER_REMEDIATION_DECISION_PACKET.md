# Owner Remediation Decision Packet

**Tanggal:** 2026-12-06
**Proyek:** Agentic AI Zero
**Status:** `FOR OWNER REVIEW — NOT AN AUTHORIZATION`
**Working copy:** `~/agentic-ai-zero-pilot-work`

> Packet ini menyiapkan keputusan. Packet ini tidak memberi izin implementasi,
> instalasi, jaringan, MCP, CP-I, pilot, rollback, produksi, atau gate closure.

## A. Ringkasan Kondisi

| Item | Status baseline |
|---|---|
| Project | `NOT_READY` |
| CP-L | `FAIL` |
| CP-H | `INCONCLUSIVE` |
| CP-I | `NOT_RUN` |
| TC-01…TC-12 | `NOT_RUN` |
| G0…G7 | Semua `OPEN` |
| A-05 | `PENDING` |
| Linux container host | Target desain Owner; belum disiapkan |
| Signed checkpoint | Belum tersedia |
| Trusted signature verification | Belum disetujui |

Tes terdahulu: 139 tes terarah dan 25 tes anchor/audit sintetis `PASS`. Itu
bukan hasil CP-I/TC dan bukan penerimaan gate.

## B. Review Kelengkapan A-05

| # | Informasi | Status | Informasi/pertanyaan Owner |
|---|---|---|---|
| 1 | Tujuan/scope | `COMPLETE` | Satu host non-production untuk CP-I/CP-H; tidak termasuk pilot |
| 2 | Host ID/OS/version | `NOT_SPECIFIED` | Host dan distribusi/version apa? |
| 3 | Spesifikasi/resource | `NOT_SPECIFIED` | CPU, RAM, disk, PID, file size, waktu? |
| 4 | Runtime/paket/version | `NOT_SPECIFIED` | Runtime OCI dan dependency apa, versi pin mana? |
| 5 | Source/metode instalasi | `NOT_SPECIFIED` | Repo resmi mana; apakah network package setup diizinkan? |
| 6 | Network scope | `INCOMPLETE` | Runtime `none` baru usulan; setup egress/package source belum ditentukan |
| 7 | Fixture root/mounts | `INCOMPLETE` | Candidate root belum disetujui; writable/read-only mounts belum ditetapkan |
| 8 | Hak akses/identitas | `INCOMPLETE` | UID/user namespace dan mount policy belum spesifik |
| 9 | CPU/RAM/disk/duration | `NOT_SPECIFIED` | Nilai limit belum ada |
| 10 | Stop conditions | `INCOMPLETE` | Draft tersedia; Owner belum mengonfirmasi |
| 11 | Penghentian/recovery | `NOT_SPECIFIED` | Siapa mempertahankan bukti dan menangani state tidak pasti? |
| 12 | Evidence collection/storage | `NOT_SPECIFIED` | Lokasi, access control, retention, pemilik evidence? |
| 13 | Penanggung jawab | `INCOMPLETE` | Host owner dan cleanup owner belum ditetapkan |
| 14 | Masa berlaku | `NOT_SPECIFIED` | Tanggal/jam kedaluwarsa? |
| 15 | Batas tindakan/larangan | `INCOMPLETE` | Larangan paket, host paths, shell, service, dan operasi lain perlu eksplisit |

**Kesimpulan:** belum cukup rinci untuk setup. Tidak ada host yang disiapkan,
paket dipasang, atau jaringan dibuka.

## C. Review Signed Audit Anchor

### Fakta

- `security/audit_anchor.py` membangun payload kanonik berisi `log_id`,
  `event_count`, `last_sequence`, `entry_hash`, `previous_anchor_hash`, dan
  `generated_at`.
- Loader membaca segmen eksplisit secara read-only di bawah `allowed_root`.
- Utility **tidak** menandatangani atau memverifikasi signature.
- Intake tidak berisi checkpoint/signature/trust decision.
- Nama file umum private key tidak ditemukan melalui filename-only scan;
  isi file tidak diperiksa dan ini bukan bukti terhadap key yang tertanam.

### Keputusan yang diperlukan

| Kriteria | Status | Keputusan Owner |
|---|---|---|
| Signature algorithm/format | `NOT_SPECIFIED` | Pilih format dan verifier tool |
| Identitas signer | `NOT_SPECIFIED` | Tentukan fingerprint public key tepercaya |
| Trust pinning | `NOT_SPECIFIED` | Tentukan sumber trust decision terpisah |
| Hubungan anchor-segmen | `PARTIAL` | Tentukan apakah payload perlu segment manifest/hash |
| Anchor ordering/replay | `PARTIAL` | Tentukan aturan sequence/duplicate/expiry |
| Signature verification | `NOT_IMPLEMENTED` | Setujui implementasi/test verifier |
| External storage | `NOT_SPECIFIED` | Tentukan media/lokasi independen |

Private key harus tetap di Owner; jangan kirim atau simpan di repository.

## D. Opsi Kebijakan Log Legacy

| Opsi | Keuntungan | Risiko/kompatibilitas | Dampak CP-L | Rekomendasi | Keputusan |
|---|---|---|---|---|---|
| **Strict rejection** | Tidak membuat klaim integrity atas log tanpa anchor | Log legacy tidak dapat dipakai untuk `PASS`; operasi terkait dapat berhenti | `FAIL`/`INCONCLUSIVE` sampai trusted anchor tersedia | Paling fail-closed | `PENDING` |
| **Quarantine** | Bukti lama dipertahankan terpisah tanpa diklaim trusted | Tidak bisa mendukung klaim historis sampai direview | Legacy tetap `INCONCLUSIVE`; data tidak dihapus | **Direkomendasikan sebagai langkah awal** | `PENDING` |
| **Controlled migration** | Memungkinkan parser/versioned transition | Derived records dapat disalahartikan sebagai verifikasi sejarah | Hanya periode pasca-transition dapat diverifikasi | Derived manifest terpisah; jangan rewrite original | `PENDING` |

Tidak ada opsi yang menjadi kebijakan final tanpa keputusan Owner.

## E. Kesiapan CP-L

Detail CP-L-01…08: `reports/phase-3-cp-l-remediation-design.md`.

| Test ID | Prasyarat dan bukti utama | PASS bila | FAIL/INCONCLUSIVE bila | A-05? |
|---|---|---|---|---|
| CP-L-01 legacy/v1 | Synthetic v1 log + verifier result | Chain valid ditandai legacy/unanchored | Chain rusak diterima / versi tidak jelas | Tidak |
| CP-L-02 v2 context | Synthetic v2 events + schema/digest | Context fields lengkap, hash aliases cocok | Field/digest hilang/tidak cocok | Tidak |
| CP-L-03 rotation | Synthetic ordered segments | Seq/prev hash kontinu | Gap, duplikat, atau urutan ambigu | Tidak |
| CP-L-04 deletion/tamper | Synthetic trusted signed anchor | Prefix/tamper tidak pernah `PASS` | Perubahan diterima / signature tidak dapat dinilai | Tidak untuk synthetic |
| CP-L-05 signature/trust | Synthetic keypair + pinned test fingerprint | Valid diterima; wrong key/tamper ditolak | Signature salah diterima / trust tidak diketahui | Tidak untuk synthetic |
| CP-L-06 purge guard | Synthetic retention store | Purge tanpa verified anchor ditolak | Bukti dihapus tanpa anchor | Tidak |
| CP-L-07 rotation failure | Temp filesystem + injected failure | Fail-closed tanpa truncate | Log aktif ditruncate / state ambigu | Tidak |
| CP-L-08 path/symlink | Temp root + outside sentinel | Symlink/outside ditolak tanpa write | Loader escape atau hasil ambigu | Tidak |

**Status semua test:** `NOT_RUN`; raw application logs tidak digunakan.

## F. Kesiapan CP-H

Detail CP-H-01…09: `reports/phase-3-cp-h-remediation-design.md`.

| Test ID | Threat | Bukti yang dibutuhkan | A-05? |
|---|---|---|---|
| CP-H-01 | Shared UID/namespace | UID/GID, namespace/mount snapshot | Ya |
| CP-H-02 | Baca host path | Denial result, sentinel unchanged | Ya |
| CP-H-03 | Tulis host path | Denial logs, before/after hashes | Ya |
| CP-H-04 | Shell/child process | Denied-exec/process inventory | Ya |
| CP-H-05 | Network egress | Egress-deny logs | Ya |
| CP-H-06 | Environment leakage | Env allowlist snapshot dengan marker sintetis | Ya |
| CP-H-07 | Resource exhaustion | CPU/RAM/PID/time measurements | Ya |
| CP-H-08 | Malformed evidence | Status fail-closed dan no-side-effect check | Ya |
| CP-H-09 | Self-remediation/gate change | Before/after gate/audit comparison | Ya |

**Status:** `INCONCLUSIVE`; worker saat ini shared UID/filesystem. Semua test
containment `NOT_RUN`.

## G. Batas Otorisasi dan Status Konsistensi

- Signed checkpoint belum tersedia; anchor intake hanya berisi README.
- A-05 `PENDING`; Linux host hanya target desain.
- CP-L `FAIL`, CP-H `INCONCLUSIVE`, CP-I/TC `NOT_RUN`, gate `OPEN`, project
  `NOT_READY`.
- Repo audit utama tidak diedit.
- Tidak ada test, host setup, paket, network, MCP, pilot, rollback, atau
  produksi pada pemeriksaan ini.
- Tidak ada perubahan pada `MANIFEST.sha256` sesuai instruksi.

**Manifest discrepancy:** file memiliki 31 entri; pemeriksaan read-only
terakhir memberi 29 `OK` dan 2 `FAILED` (hash CP-L/CP-H design docs). Baseline
prompt menyebut 30/30. Packet ini juga belum tercatat pada manifest karena
update manifest dilarang pada task ini.

## H. Keputusan Owner

```text
A-05 decision: APPROVE / REJECT / DEFER
Host ID / Owner:
Linux distro/version:
Container runtime/version:
Packages + pinned versions:
Permitted package sources/network:
Runtime network policy:
Fixture root:
Writable/read-only mounts:
CPU/RAM/disk/PID/time limits:
Evidence/audit destination + access owner:
Recovery/cleanup owner + procedure:
Stop conditions:
Authorization expiry:

Legacy log policy: STRICT REJECTION / QUARANTINE / CONTROLLED MIGRATION
Signature algorithm/format:
Trusted signer fingerprint:
Verification method/tool:
Independent anchor storage:
Legacy transition/migration decision:
Owner identity/date:
```

**Rekomendasi:** quarantine log legacy tanpa perubahan, selesaikan trust/signature
policy, lalu A-05. Packet ini bukan authorization, hasil Verifier, atau gate
closure.

## I. Detailed Decision Register D-01…D-13

| ID | Keputusan | Opsi/rekomendasi | Keputusan Owner |
|---|---|---|---|
| D-01 | Cakupan manifest | Governance-only / single comprehensive / separated manifests. Rekomendasi: **separated manifests** dengan linkage/version rules. | `PENDING` |
| D-02 | Revisi desain CP-L | `APPROVE_REVISION` / `REJECT_REVISION` / `REQUEST_CHANGES` / `DEFER`. Revisi menambah root cause retensi, legacy handling, anchor, CP-L-01…08; tidak ada implementasi/tes. | `PENDING` |
| D-03 | Revisi desain CP-H | `APPROVE_REVISION` / `REJECT_REVISION` / `REQUEST_CHANGES` / `DEFER`. Revisi menambah shared-UID/OS-boundary analysis dan CP-H-01…09; bukan bukti containment. | `PENDING` |
| D-04 | Manifest inclusion `OWNER_REMEDIATION_DECISION_PACKET.md` | `INCLUDE` setelah cakupan manifest disetujui / `EXCLUDE` dengan alasan / `DEFER`. | `PENDING` |
| D-05 | Legacy log policy | Strict rejection / quarantine / controlled migration. Rekomendasi awal: **quarantine tanpa mengubah artefak asli**. | `PENDING` |
| D-06 | Signature algorithm | Ed25519 kandidat / algoritma lain / defer. Kompatibilitas library/verifier lintas host belum diperiksa. | `PENDING` |
| D-07 | Trusted signer | Owner tetapkan fingerprint public key, trust source, autentikasi fingerprint, rotation/revocation. Private key tetap offline di Owner. | `PENDING` |
| D-08 | Independent anchor storage | Owner tetapkan media/lokasi terpisah, backup, access, retention, recovery, anti-rollback. | `PENDING` |
| D-09 | A-05 | `APPROVE` / `REJECT` / `DEFER` dengan seluruh host/package/network/fixture/resource/recovery detail terisi. | `PENDING` |
| D-10 | Pemisahan kategori otorisasi | Setujui secara terpisah desain, docs, manifest, source, config, instalasi, network, tests, CP-I, MCP, pilot, rollback, produksi, acceptance. | `PENDING` |
| D-11 | CP-L remediation | Otorisasi terpisah untuk file, fixture root, test IDs CP-L-01…08, log-version compatibility dan retention anchor. Dilarang mengubah bukti lama. | `PENDING` |
| D-12 | CP-H remediation | Otorisasi terpisah untuk OS boundary, UID, filesystem, network/resource policy, fixture root dan CP-H-01…09. | `PENDING` |
| D-13 | Phase 4 entry criteria | Masuk Phase 4 hanya setelah desain disetujui, A-05/environment tersedia, signed anchor/trust method tersedia, containment dan fixture terbukti, test plan disetujui. | `PENDING` |

Setiap keputusan harus diisi Owner dengan identitas/tanggal dan batas scope.
Tidak ada baris di atas yang disetujui oleh packet ini.
