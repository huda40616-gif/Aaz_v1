# Independent Verifier — Code Boundary and Isolation Limit

## Implemented code boundary

`ProcessVerifier` invokes a fixed Python module with bounded JSON input/output,
a minimal environment allowlist, closed inherited file descriptors, no user
site-packages, bytecode writes disabled, a timeout, and a new process session.
The worker accepts only the versioned evidence protocol and imports the
read-only `Verifier`; it has no `AgentRuntime`, `ToolRegistry`, approval API,
or remediation API.

The parent rejects duplicate/unknown response fields, invalid statuses,
oversized findings/evidence, and secret-like response content. A worker
response of `PASS` is downgraded to `INCONCLUSIVE` while OS isolation remains
unproven.

## Not an OS security boundary

The worker still runs under the same OS identity and filesystem permissions as
the parent. The code changes do not prevent a compromised Python process from
opening files, creating files, spawning processes, or accessing the network.
The reduced environment and API surface are defense-in-depth, not containment.

No container, namespace, dedicated UID, seccomp profile, mount policy, network
policy, cgroup limit, host provisioning, or installation was performed. A-05
and CP-H remain pending/inconclusive until an Owner-approved environment and
independent OS-level evidence exist.

## Validation boundary

This is a static implementation description only. No tests, CP-H, host
validation, or runtime checks were run. The proposed regression coverage
includes malformed and duplicate protocol fields, response-size limits,
secret-like output rejection, timeouts, and the `PASS` downgrade without
isolation evidence.
