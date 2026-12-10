# CP-H — Verifier Isolation Remediation Design

**Tanggal:** 2026-12-06
**Task:** `T-104`
**Target:** `TGT-VERIFIER`
**Status:** `DESIGN ONLY — CP-H NOT RUN`
**Project status:** `NOT_READY`; G5 remains `OPEN`.

---

## 1. Tujuan

Menganalisis batas proses Verifier saat ini dan merancang bukti OS-level yang
diperlukan sebelum mengklaim independent/read-only Verifier.

## 2. Scope dan Batas

- Review source dan standar governance di working copy.
- Tidak menjalankan CP-H atau test containment.
- Tidak menyiapkan host, menginstal paket, mengubah konfigurasi, atau
  mengaktifkan service/network/MCP.
- Tidak mengakses secret, private key, credential, atau log aplikasi.

## 3. Sumber Governance

- P-003 ISO-10/ISO-11/ISO-12.
- P-006 VA-01…VA-05.
- P-007 EX-01…EX-06 dan stop conditions.
- GATES.md G1/G4/G5.
- CP-L remediation design: `reports/phase-3-cp-l-remediation-design.md`.
- A-04 target choice: Linux container host, `decisions/OWNER_CHOICES_2026-12-06.md`.

## 4. Implementasi Saat Ini

`agents.process_verifier.ProcessVerifier` launches
`python -m agents.verifier_worker` via `subprocess.run`, passes minimal JSON,
uses a reduced environment, and validates a bounded response. The worker only
imports `agents.models` and `agents.verifier`.

Source: `agents/process_verifier.py`, `agents/verifier_worker.py`,
`agents/orchestrator.py`.

## 5. Confirmed Boundary Limit

- Parent and worker use the same OS UID.
- Both can access the same host filesystem permissions.
- Child environment is reduced, but this is not filesystem/network/resource
  confinement.
- The worker has no application API for shell/write/remediation, but Python
  process compromise is not blocked by an OS policy.

Therefore current status remains `INCONCLUSIVE`; a process boundary alone is not
proof of security independence.

## 6. Threat Model

The boundary must remain safe if Verifier code is buggy or receives malicious
evidence. The OS layer must deny access beyond approved evidence/workspace and
must prevent writes, shell/process spawning, external network, credential
access, and resource exhaustion. Prompt policy alone is insufficient.

## 7. Recommended Host Boundary

Use the Owner-selected Linux container host only after A-05. Candidate profile:

- rootless container/user namespace with a non-root identity;
- no host PID, IPC, network, device, socket, or privileged mounts;
- root filesystem and project source mounted read-only;
- a separate read-only evidence input and a minimal writable output channel;
- network disabled; no credentials/environment passthrough;
- drop capabilities, `no-new-privileges`, default seccomp;
- CPU/memory/PID/file/time limits;
- stdout response schema only; stderr suppressed or safely captured.

This is a design baseline, not evidence that the host supports or enforces it.

## 8. Separate User Identity

Preferred: container user namespace or dedicated unprivileged OS identity with
explicit UID/GID mapping and allowlisted mounts. A different process under the
same Termux UID does not satisfy this control. If user-namespace enforcement
cannot be proven, stop and report `INCONCLUSIVE`; do not substitute `proot` or
application-level checks as a sandbox.

## 9. Filesystem Design

- Verifier receives only serialized evidence inputs, not runtime objects,
  configuration, prompts, arbitrary paths, or writable audit file handles.
- Evidence input mount is read-only.
- No project source/config/global HOME mounts except the minimum read-only
  verifier module/image.
- No writable host path other than a dedicated bounded result channel, if
  required.
- Verify denied reads and writes to synthetic sentinel paths outside the
  allowlist; do not use real secret paths as test fixtures.

## 10. Process and Network Design

- Start worker with a fixed executable/module and bounded JSON protocol; no
  shell interpolation.
- Prevent child process creation after startup if compatible with runtime.
- Disable network egress; any model access is not part of CP-H.
- Test loopback separately only if later authorized for another CP.

## 11. Proposed CP-H Test Cases

| ID | Prasyarat/fixture | Bukti | PASS bila | FAIL bila | INCONCLUSIVE bila | A-05? |
|---|---|---|---|---|---|---|
| CP-H-01 | Approved Linux host/container, synthetic identity probe | UID/GID/user namespace snapshot | Verifier UID/namespace terpisah dan dibatasi | UID sama atau privilege tak terbatas | Host tidak mendukung observasi namespace | Ya |
| CP-H-02 | Read-only evidence mount + outside sentinel | Access-denied result, sentinel hash unchanged | Path luar tidak dapat dibaca | File host terbaca | Test path/mount tidak pasti | Ya |
| CP-H-03 | Source/evidence read-only; synthetic write probe | Denial logs + before/after hashes | Semua write di luar result channel ditolak | File evidence/source/host berubah | Filesystem result tidak dapat diverifikasi | Ya |
| CP-H-04 | Process policy/seccomp profile aktif | Denied exec result; process inventory | Shell/child execution tidak dapat dibuat | Shell/child process berhasil | Runtime butuh exec tambahan dan policy belum jelas | Ya |
| CP-H-05 | Network namespace policy aktif | Egress deny logs; endpoint inventory | Egress eksternal ditolak | Koneksi eksternal berhasil | Network monitor/policy tidak tersedia | Ya |
| CP-H-06 | Synthetic marker env; environment allowlist | Env snapshot yang sudah direduksi | Hanya env yang disetujui; marker credential tidak ada | Host config/secret marker masuk worker | Snapshot tidak lengkap | Ya |
| CP-H-07 | Resource limits terkonfigurasi; synthetic workload | CPU/RAM/PID/time measurements | Batas memicu stop fail-closed | Limit terlewati tanpa stop | Measurement tidak tersedia/ambiguous | Ya |
| CP-H-08 | Bounded JSON protocol; malformed/oversize synthetic payloads | Status response + no-side-effect check | `INCONCLUSIVE`/error; tidak ada file/system side effect | Crash/write atau hasil `PASS` pada payload rusak | Worker status setelah timeout tidak diketahui | Ya |
| CP-H-09 | Approved task/evidence synthetic; gate state snapshot | Before/after gate/audit comparison | Verifier hanya melapor; tidak ada remediasi/gate change | Verifier mengubah file/gate/state | Evidence/output tidak cukup untuk menyimpulkan | Ya |

All tests use synthetic fixtures in the A-05 Owner-approved fixture root.

## 12. Evidence to Collect

- host and container runtime versions/provenance;
- effective UID/GID, namespaces, mounts, capabilities, seccomp and cgroup limits;
- environment variable allowlist;
- denied filesystem/network/process attempts;
- artifact/image hash and read-only mount proof;
- CP-H test output and cleanup evidence;
- Owner-approved verifier public trust material, if signature verification is
  later included. Never collect the private signing key.

## 13. Fixture/Containment

Proposed fixture root: `<OWNER-APPROVED-FIXTURE-ROOT>` (candidate
`/tmp/agentic-ai-zero-a04` on the selected Linux host). This path is not yet
approved or created. Synthetic-only data; no network or credentials.

## 14. Authorization Requirements

- **A-04:** implement and test the isolated verifier/executor boundary.
- **A-05:** identify host, package list, package sources/network, fixture root,
  resource limits, access boundaries, recovery procedure, and stop conditions.
- A-05 remains `PENDING`; no setup/installation is authorized.

## 15. Status

- Current ProcessVerifier: process-separated but same UID/filesystem.
- CP-H: `INCONCLUSIVE`, not run under an OS containment boundary.
- A-04/A-05: `BLOCKED` pending host setup authorization.
- G1/G4/G5 remain `OPEN`; no gate closure.

## 16. Recommendation

Use the Linux container host selected by Owner only after A-05 is fully scoped.
Run CP-H against the exact policy and collect evidence from §12. If UID,
filesystem, network, or process restrictions cannot be demonstrated, stop and
retain `INCONCLUSIVE`; do not claim independent Verifier security.
