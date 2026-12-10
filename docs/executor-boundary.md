# Executor Boundary — Code-Level Controls

## Implemented code checks

- Planner output is validated against registered tool names and the strict
  `PolicyEngine` schemas before a task is prepared.
- `edit_file` and `create_directory` are denied even if a custom registry
  registers handlers for them; only Writer-backed `write_file` is offered as a
  default mutation.
- `AgentRuntime` stores a per-task snapshot containing the tool name, exact
  arguments, fingerprint, and any approval ID.
- Every call to `AgentRuntime.execute()` must match that prepared snapshot.
  Read actions are bound as well as approval-required actions; a caller cannot
  reuse a live task ID with different read arguments.
- Prepared actions are one-shot. The runtime consumes the snapshot before
  invoking a handler; uncertain execution results require a new task rather
  than replay.
- The Executor keeps its own immutable-by-comparison snapshot, rejects
  modified or foreign snapshots, and no longer has approval or rejection
  methods. Approval decisions are recorded through the Runtime boundary.
- `AgentRuntime` exposes `list_tools()` rather than a public handler registry;
  the registry and approval manager are internal implementation fields. The
  registry is frozen and bound to one Runtime when constructed; direct
  `ToolRegistry.call()` without the Runtime capability is rejected.
- The default registry exposes reads and Writer-backed `write_file`; Writer
  remains CREATE-only and receives the runtime Task ID as Target ID.

## Limits

These are application-level controls. Python code in the same process can
still introspect private attributes, and a custom registry supplied before
Runtime construction remains trusted application composition. They do not
constrain a compromised process at the OS level. No shell tool is registered
by the default runtime, but this is not a substitute for a sandbox.

Path enforcement remains in `WorkspaceGuard`/Writer. Target-lock state is
process-local; restart recovery fails closed rather than authorizing a replay.
The host/container boundary and CP-I evidence remain unavailable pending A-05.

No tests or runtime validation were run for these changes.
