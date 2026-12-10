# ROLE-02 Build Evidence — Project Role Configuration

**Date:** 2026-12-07  
**Task ID:** T-106  
**Target ID:** TGT-ROLES  
**Scope:** Project-local OpenCode v2.3.2 configuration and six Markdown role
profiles in `~/agentic-ai-zero-pilot-work`.  
**Status:** `IN_PROGRESS` — static configuration, Build proposal checks, and
current project suite pass; effective OpenCode permissions and full P-004
acceptance remain unverified.

## Changes in this scope

- Replaced the prior project config with v2-shaped `providers`, ordered
  `permissions`, custom-agent definitions, and `default_agent`.
- Configured only `llama_cpp/qwen2.5-0.5b-instruct-q4_0` at
  `http://127.0.0.1:8080/v1`; no API key or external-provider fallback is
  configured.
- Added/retained the six callable profiles: Orchestrator, Planner,
  Build/Implementer, Explore/Auditor, Reviewer, and Independent Verifier.
- Removed the free-standing OpenCode `executor` profile. Executor remains a
  Runtime component; Writer remains a separate service.
- Added a Python `BuildImplementer` proposal-only stage for `write_file`,
  including metadata-only proposal output, pre-approval Reviewer checks, and
  proposal revalidation before Runtime approval.
- Marked nested backup profiles and unused built-in profiles disabled in the
  project config.
- Denied direct edit, shell, external-directory, web, execute, skill, and grep
  actions. Environment-file reads are denied. Build is explicitly
  proposal-only.
- Updated the root README to distinguish profile configuration from runtime
  integration and to avoid claiming CP-H/Verifier independence.

## Evidence

1. Official OpenCode v2.3.2 tagged schema/source reviewed:
   - `packages/schema/src/config.ts`: `providers`, ordered `permissions`,
     `default_agent`, and `agents` are v2 config fields.
   - `packages/schema/src/config/agent.ts`: supported agent modes are
     `subagent`, `primary`, and `all`.
   - `packages/schema/src/permission.ts`: rule effects are `allow`, `deny`,
     and `ask`.
   - `packages/ai/package.json` and
     `packages/ai/src/providers/openai-compatible.ts`: the provider package
     export and OpenAI-compatible base URL interface.
2. Command:

   ```text
   python -m unittest discover -s tests -p 'test_opencode_project_config.py' -v
   ```

   Result: **PASS — 6 tests**. Tests check JSON/config shape, local-only
   provider routing, six top-level profiles, disabled nested backups,
   proposal/mutation permission boundaries, environment-file deny rules, and
   profile frontmatter.
3. Focused Build and orchestration commands:

   ```text
   python -m unittest discover -s tests -p 'test_build_proposal.py' -v
   python -m unittest discover -s tests -p 'test_multi_agent_e2e.py' -v
   ```

   Result: **PASS — 4 Build tests and 11 end-to-end orchestration tests**,
   including rejection and invalidation of an altered proposal before Runtime
   approval.
4. Full project test command, with `TMPDIR` set to the project-local
   `.role02-test-tmp` directory and bytecode generation disabled:

   ```text
   TMPDIR="$PWD/.role02-test-tmp" PYTHONDONTWRITEBYTECODE=1 \
     python -m unittest discover -s tests -p 'test_*.py'
   ```

   Result: **PASS — 408 tests, 2 skipped**. The output included Python
   `ResourceWarning` messages for unclosed SQLite connections in existing
   tests; they did not fail the suite. The temporary directory was empty after
   execution and removed. The two skips are the existing conditional GGUF
   integrity tests because the model file is absent; no model or dependency
   was downloaded.
5. `sha256sum -c governance/MANIFEST.sha256`: **29 OK, 2 FAILED**. The
   pre-existing mismatches are
   `reports/phase-3-cp-l-remediation-design.md` and
   `reports/phase-3-cp-h-remediation-design.md`; no hashes for those unrelated
   design artifacts were silently replaced. The updated STATUS, Task Register,
   and this report verify against their manifest entries.

## Limits and unresolved requirements

- These are static configuration checks, not an OpenCode runtime permission
  test. The OpenCode process was not run under an isolated `HOME`,
  `XDG_CONFIG_HOME`, `TMPDIR`, and `OPENCODE_CONFIG`; inherited/global config
  was not inspected.
- No local model file or inference server was available/verified; no inference
  request was made. Provider routing is configuration only.
- Python Build is deterministic proposal metadata derived from the Planner
  step, not a separate model/process; OpenCode Markdown roles are not invoked
  by `MultiAgentOrchestrator`. The existing AgentLoop remains a separate
  legacy combined path and was not converted by this change.
- Static review still finds Worker JSON accepts caller-supplied workspace and
  approval metadata; same-UID process separation is not authenticated IPC or
  an OS boundary. No exploitability claim is made by this report.
- Runtime approval has no authenticated Owner principal or scoped
  attempt-bound capability. The Target ID lock is process-local; there is no
  durable fencing, separate transactional Publication Journal/Target
  Registry, or atomic publication/recovery evidence.
- CP-H remains `INCONCLUSIVE`; CP-I remains `NOT_RUN`; CP-L remains `FAIL`.
  A-05 is `PENDING`, G0–G7 remain `OPEN`, and the project remains `NOT_READY`.

## Next required work

1. Implement application-level approval/capability and authenticated
   Runtime-mediated Worker IPC; label these as application controls, not OS
   isolation.
2. Implement durable Target Registry/fencing, Publication Journal, atomic
   no-replace publication, and crash reconciliation, then test with isolated
   synthetic fixtures.
3. Validate effective OpenCode permissions only in the isolated project-local
   test environment required by `AGENTS.md` §12.5.
4. Keep CP-H/CP-I and CP-L blocked until their separate platform/trust evidence
   exists. The Owner retains all gate and operational-acceptance authority.
