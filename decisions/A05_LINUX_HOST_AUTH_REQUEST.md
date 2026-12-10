# A-05 — Linux Container Host Setup Authorization Request

**Status:** `PENDING OWNER AUTHORIZATION`
**Target design:** Owner selected Linux container host (2026-12-06).
**This request does not authorize any setup by itself.**

## 1. Scope Proposed for Approval

If approved, setup would be limited to one named, non-production Linux host and
one isolated test environment for CP-I/CP-H. No pilot, MCP, FreeLLMAPI, user
data, credential, or rollback activity is included.

## 2. Owner Must Complete Before Approval

| Item | Owner value |
|---|---|
| Host identifier / owner | `PENDING` |
| Linux distribution/version | `PENDING` |
| Container runtime/version | `PENDING` |
| Package names and pinned versions | `PENDING` |
| Official package sources permitted | `PENDING` |
| Network allowed during setup | `PENDING` |
| Runtime container network policy | Proposed `none`; Owner confirmation pending |
| Fixture root on host | Proposed `/tmp/agentic-ai-zero-a04`; pending |
| Writable mount | One synthetic test workspace only; pending |
| Read-only mounts | Source/image and evidence inputs; pending |
| CPU/memory/PID/file/time limits | `PENDING` |
| Audit/output location and owner | `PENDING` |
| Recovery/cleanup owner and procedure | `PENDING` |
| Stop conditions | See §4; Owner confirmation pending |

## 3. Candidate Package Set (Not Authorized)

Do not install until host distribution and package sources are approved. A
rootless Podman implementation may require a distribution-specific set such as
Podman, an OCI runtime (`crun` or approved equivalent), and rootless storage
helpers. Exact package names/versions must be derived from the selected host
and approved before any package manager runs.

No Docker socket, privileged container, host network, or credential mounts are
proposed.

## 4. Proposed Stop Conditions

Stop immediately if:

- containment/UID/mount/network restrictions cannot be demonstrated;
- package source or version differs from Owner approval;
- any secret, credential, personal data, repo audit path, or global config is
  requested or reached;
- egress occurs outside the approved setup allowlist;
- fixture escapes its approved root;
- process/resource limit is bypassed or ambiguous;
- cleanup might remove or alter user evidence.

No automatic rollback or deletion is authorized.

## 5. Proposed CP-I/CP-H Evidence Plan

After A-05 approval only:

1. Capture host/runtime identity and image/package hashes.
2. Verify separate UID/user namespace, read-only source mount, and one writable
   fixture mount.
3. Execute CP-H-01…09 and CP-I-01…03 with synthetic data.
4. Confirm network policy and resource/time limits.
5. Preserve raw test results and cleanup evidence in an Owner-approved location.
6. Independent Verifier reviews evidence read-only; Owner alone interprets and
   may close gates.

## 6. Authorization Block

```text
A-05 decision: APPROVE / REJECT / DEFER
Host:
Packages + versions:
Permitted setup network sources:
Runtime network policy:
Fixture root:
Resource limits:
Audit/evidence destination:
Recovery/cleanup procedure:
Owner identity/date:
```

Until this block is completed by Owner, A-05 remains `PENDING`; no host setup,
package installation, or network access may occur.
