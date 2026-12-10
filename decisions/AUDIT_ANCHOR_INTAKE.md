# Offline Audit Anchor Intake

**Status:** `WAITING OWNER-SIGNED ARTIFACT`
**Scope:** CP-L evidence only; this does not close G5.

## Required Owner-Provided Artifacts

Place the following under `evidence/audit-anchors/`:

1. `checkpoint.json` — canonical payload produced by
   `security.audit_anchor.build_anchor_payload`.
2. `checkpoint.sig` — detached signature over the exact canonical payload
   bytes. Do not include or transmit a private key.
3. `signer-info.md` — algorithm, signer key fingerprint, signing time, and
   tool/version used.
4. `OWNER-TRUST-DECISION.md` — explicit Owner decision pinning the trusted
   signer fingerprint and acceptable signature-verification method.

Do **not** place raw audit logs, event details, credentials, private keys, or
personal data in this intake directory.

## Owner-Side Payload Preparation

Only run this on a log root the Owner has approved. List retained segments in
chronological order (oldest retained segment first); do not concatenate or edit
the log files. The helper is read-only and emits only checkpoint metadata:

```python
from pathlib import Path
from security.audit_anchor import (
    build_anchor_payload_from_files,
    canonical_anchor_bytes,
)

root = Path("OWNER_APPROVED_AUDIT_ROOT")
segments = [
    root / "audit.jsonl.3",
    root / "audit.jsonl.2",
    root / "audit.jsonl.1",
    root / "audit.jsonl",
]
segments = [path for path in segments if path.exists()]
payload = build_anchor_payload_from_files(
    segments,
    allowed_root=root,
    log_id="OWNER_ASSIGNED_LOG_ID",
)
(Path("evidence/audit-anchors") / "checkpoint.json").write_bytes(
    canonical_anchor_bytes(payload)
)
```

The helper rejects corrupt chains, symlinks, paths outside `allowed_root`, and
legacy events missing the current context schema. Do not edit legacy logs to
make them pass; agree on a migration/retention plan first.

## Verification Boundary

- The current utility builds and validates the checkpoint payload only; it
  does **not** verify digital signatures.
- A signature and public key supplied together are not sufficient trust by
  themselves. Owner must pin the signer fingerprint separately.
- CP-L remains `FAIL` until signature verification is implemented and tested,
  the Owner-approved anchor is stored outside the mutable audit-log rotation,
  and deletion/rollback detection is demonstrated.
- The Owner may sign offline and provide only the payload/signature/public
  verification material. The agent must never access the private key.

## Current Result

No application audit file has been read or anchored. The anchor tests use
synthetic logs only. No gate is closed.

Filename-only scan in the working copy (including hidden paths) for common
private-key names/extensions (`*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.asc`,
`*.gpg`, `*.pgp`, `*.p8`, `*.ppk`, `*.der`, `*private*`, `*id_rsa*`,
`*id_ed25519*`) found no matches. No file contents, `.env`, or secret-bearing
configuration were inspected. This does not rule out key material embedded in
arbitrary files; do not treat it as a cryptographic repository scan.
