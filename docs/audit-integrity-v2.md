# Audit Integrity v2 — Implementation Boundary

## Status

This document describes the code-level CP-L remediation in the working copy.
It is not a CP result, a trusted signature verification, or a gate decision.
CP-L remains `FAIL` until independent evidence and an Owner-approved trust
anchor are available.

## Local event-chain checks

`security.audit.verify_event_chain()` checks:

- non-empty event input;
- valid, contiguous sequence numbers beginning at zero;
- `GENESIS_HASH` on the first event;
- `prev_hash` continuity;
- SHA-256 digest and `hash`/`entry_hash` consistency;
- required audit context fields.

It distinguishes local states including `VALID`, `INCOMPLETE`, `MISSING`,
`TAMPERED`, and `UNVERIFIABLE`. `VALID` means only that the supplied local
events are structurally consistent. The result separately reports external
anchor status as `UNVERIFIABLE`.

## Segment rotation and retention

- The active segment is rotated to a new, exclusively created
  `audit.jsonl.segment.<first-sequence>` file.
- Existing segments are preserved; automatic purge and in-place shifting are
  disabled.
- `backup_count` limits the number of archived segments. If capacity is
  exhausted, or a segment cannot be safely created, recording fails closed.
- Each appended record is flushed and fsynced. Segment creation is followed by
  a directory fsync.
- Thread and advisory process locks serialize writers; an instance that detects
  segment-set or metadata drift refuses to append.
- The v2 retention sidecar is create-only. The older `.retention.json` file,
  if present, is not overwritten.
- If the v2 or legacy retention marker exists but no event segment remains,
  startup refuses to reset the chain. This detects loss when local retention
  state survives.
- On recovery, all recognized segments are read and checked together. Missing,
  malformed, legacy-unverifiable, or out-of-order history prevents resuming
  the logger; no automatic truncation, repair, migration, or purge occurs.

This intentionally trades availability/storage growth for evidence
preservation. An operator must decide how to handle a full store; this code
does not delete historical evidence.

## Offline anchors and trust

Anchor payload format v2 includes an anchor sequence, complete event count,
last sequence/hash, and previous-anchor payload hash. Payload construction
requires a locally valid chain from sequence zero. Chained anchors are checked
for ordering, log identity, increasing event sequence, and predecessor hash.

The project does **not** implement a cryptographic signature algorithm or
contain a trusted public-key pin. `verify_signed_anchor_chain()` therefore
returns `UNVERIFIABLE` unless the caller supplies both an Owner-pinned
fingerprint and a separately reviewed signature-verification callback.
`verify_events_against_signed_anchors()` compares the local complete chain to
that verified checkpoint and distinguishes missing history, an unanchored
suffix, and a mismatched tail.

A callback returning `True` is not, by itself, evidence that the callback or
trust material is sound. Production use requires an Owner-approved verifier,
trust source, signed artifact, independent anchor storage, and independent
review. Private keys remain outside the application.

## Limits

- Hash chains alone cannot authenticate a fully rewritten log.
- A local retention sidecar or segment inventory is not an external trust
  anchor.
- If every local segment and every local retention marker is deleted together,
  the application cannot infer that history existed. Only an independently
  retained, Owner-trusted signed anchor can detect that case.
- A signed checkpoint proves only the exact payload and signer trust
  established by the external verification procedure; it does not prove
  historical completeness without a verified chain from the required origin.
- Legacy logs missing required context are not rewritten or silently accepted.
  Recovery may stop and require a separately authorized Owner disposition.
- No application audit log, private key, or external host was inspected for
  this implementation.

## Validation plan (not executed)

Review and authorize synthetic tests for sequence gaps, deleted prefixes,
tampered events, duplicate/empty segments, crash points during segment
creation, capacity exhaustion, no-purge behavior, anchor-chain replacement,
untrusted fingerprints, invalid signatures, and suffixes after the last signed
checkpoint. No test, CP, or benchmark has been run for this change.
