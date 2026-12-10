# Role Mapping v2 — P-004 Alignment

## Canonical agent roles

The ratified P-004 taxonomy is represented by `agents.models.ROLE_NAMES`:

| Canonical role | Implementation mapping | Capability boundary |
|---|---|---|
| Orchestrator | `MultiAgentOrchestrator` | Coordinates workflow; it does not own Owner decisions or write files directly |
| Planner / Architect | `Planner` | Produces a validated plan; does not execute tools |
| Build / Implementer | `NOT_IMPLEMENTED` as a dedicated multi-agent role; `AgentLoop` is a legacy combined path | The legacy loop requests approved tool actions; it is not an independent Build stage |
| Explore / Auditor | `Researcher` | Reads allowlisted local sources; no write/execute API |
| Reviewer | `Reviewer` | Reviews records; no runtime/tool handle |
| Independent Verifier | `ProcessVerifier` + `Verifier` | Receives bounded evidence and reports verification status only |

Executor is a bounded **component**, not one of the six canonical P-004 roles.
Writer is a separate **service**, not an agent role. The default registry exposes
Writer-backed `write_file`; Writer remains CREATE-only.

## Code-level permissions

`ROLE_CAPABILITIES` is an immutable mapping for the declared capability sets.
`AgentMessage` accepts the canonical roles and the Executor component. The
historical `researcher` role string remains accepted for deserializing older
messages, but new Orchestrator research events use `explore`.

The `Build/Implementer` role is not implemented as a distinct stage: the current
multi-agent workflow has no Build agent between Planner and Executor. The
legacy `AgentLoop` combines action selection and Runtime requests and is not
counted as an independent Build role. No new autonomous role, direct write
capability, or `.opencode/` configuration was added.

## Limits

These are application-level mappings, not OS-enforced permissions. Python
objects and modules share one UID/process environment except for the Verifier
worker process, which also shares the UID/filesystem. The mapping does not prove
CP-C/CP-H or containment. A dedicated Build role and independently enforced
runtime boundaries require separate design/evidence; no gate is closed by this
mapping.
