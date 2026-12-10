# Recommendation 4: Resume Test Isolation Design

## Purpose

Design isolated testing for two resume tests that are blocked by the import error in `agents/agent_loop.py`:
- `test_approved_write_executes_then_completes` (test_agent_loop.py:105)
- `test_wrong_approval_id_does_not_execute` (test_agent_loop.py:145)

## Design Overview

The design uses temporary isolation units to validate approval flow without requiring the actual `agents/agent_loop.py` module to be fixed first. The tests use synthetic data, mock handlers, and temporary workspaces.

### A. Valid Approval Test

**Goal:** Prove that a valid approval ID causes the executor to proceed and complete the task.

**Test Components:**
- `tempfile.TemporaryDirectory()` — isolated workspace
- `tempfile.TemporaryDirectory()` — temporary database/audit logger
- `unittest.TestCase.setUp()` — standard test lifecycle
- `unittest.mock.Mock` — read_handler, write_handler, fake_provider
- `ToolRegistry` — registered tools (read_file, write_file)
- `AgentRuntime` — with temporary audit path and task manager
- `AgentLoop` — under test
- `sentinel_calls` list — to verify tool handler was invoked

**Sentinel Pattern (from design guidelines):**
```python
sentinel_calls = []
def sentinel_handler(*args, **kwargs):
    sentinel_calls.append({"called": True})
```

**Valid Approval Criteria:**
1. Approval ID valid → received by ApprovalManager
2. ApprovalManager validates approval → proceeds
3. Executor only called after valid approval → write_handler called
4. WorkspaceGuard limits writing → only within temp workspace
5. No writing outside workspace → fail closed
6. Task only COMPLETED after successful execution
7. Audit event records relevant transiti

**Test Flow:**
1. Set up temp directory, temp DB, audit logger
2. Create ToolRegistry with mock read_handler and write_handler
3. Create fake_provider Mock, LLMClient, AgentRuntime
4. Create AgentLoop(runtime=runtime, max_iterations=5)
5. Call `loop.start("Tulis Halo ke file")` → returns pending session
6. Verify pending.status == "waiting_approval"
7. Call `loop.resume(pending.session_id, pending.approval_id)` with valid ID
8. Verify result.status == "completed"
9. Verify write_handler.assert_called_once_with(path="/tmp/contoh.txt", content="Halo")
10. Verify task status == COMPLETED
11. Audit log contains expected events

**Invalid Approval Criteria (opposite):**
1. Approval ID salah → ditolak
2. Executor tidak dipanggil → write_handler.assert_not_called()
3. Sentinel handler tidak dipanggil → sentinel_calls == []
4. Tidak terjadi penulisan → write_handler not called
5. Task tidak menjadi COMPLETED → status rejected or failed
6. Penolakan tercatat dengan benar → approval decision recorded

**Invalid Approval Test Flow:**
1. Set up same isolated environment
2. Call `loop.start("Tulis Halo")` → pending session
3. Call `loop.resume(pending.session_id, "approval-yang-salah")`
4. Expect AgentLoopError to be raised
5. Verify write_handler.assert_not_called()
6. Verify session status remains "waiting_approval" (or transitions to rejected)
7. Verify task status == FAILED

### B. Isolasi Wajib (Required Isolation)

**Temporary Directory Structure:**
```
/tmp/agentic-ai-zero-r03/ (or TMPDIR-set directory)
  ├── audit.jsonl (temporary audit logger)
  ├── tasks.db (temporary database)
  ├── workspace/ (synthetic workspace for tool operations)
  └── test_isolate.py (test script)
```

**Synthetic Task:** "Tulis Halo ke file" with synthetic content "Halo"
**Synthetic Approval:** Generated approval_id from `loop.start()`
**Mock/ sentinel tool handler:** To prove tool was actually called

**No Production Access:**
- No provider production access
- No external API calls
- No credential sungguhan
- No real model invocation

### C. Test Design Summary Table

| Aspect | Valid Approval | Invalid Approval |
|--------|---------------|-----------------|
| Approval ID | Valid (from loop.start()) | "approval-yang-salah" |
| Sentinel calls | ≥ 1 (handler invoked) | == [] (handler not invoked) |
| write_handler | called_once_with() | not_called() |
| Task status | COMPLETED | FAILED / rejected |
| Session status | completed | waiting_approval / rejected |
| Audit events | transiti tercatat | penolakan tercatat |

## Prerequisites Before Owner Execution

1. `agents/agent_loop.py` must be restored with valid Python code (RF1 from main audit)
2. Temporary directory available at `/tmp/agentic-ai-zero-r03/` or via `TMPDIR`
3. Python 3.14.10 environment with pytest 9.2.0
4. unittest, tempfile, pathlib, unittest.mock available (standard library)
5. All dependencies installable: agents, runtime, security packages

## Verification Method

After owner restores `agents/agent_loop.py`:
```bash
python3 -m pytest tests/test_agent_loop.py::AgentLoopTests::test_approved_write_executes_then_completes \
    tests/test_agent_loop.py::AgentLoopTests::test_wrong_approval_id_does_not_execute -v
```

Expected: Both tests run (no longer NOT_RUN). Results depend on actual logic PASS/FAIL.

If `agents/agent_loop.py` is not yet restored, the isolation design above can be implemented as a standalone test module using the sentinel pattern, independent of the broken import chain.