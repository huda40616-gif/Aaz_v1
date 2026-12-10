# Recommendation 6: Proposed Remediation and Test Execution

## A. Read-Only Findings

### F1-IMPORT-001: Import Error — Root Cause
- **File:** `agents/agent_loop.py` line 1
- **Content:** `[BACKUP OF agents/agent_loop.py]` — not valid Python
- **Impact:** Blocks `from agents.agent_loop import AgentLoop, AgentLoopError` 
- **Affected Tests:** `test_approved_write_executes_then_completes`, `test_wrong_approval_id_does_not_execute`
- **Status:** CONFIRMED — file contains backup marker instead of module code

### F2-BACKUP-001: Backup File Classification
- **Files:** `agents/agent_loop.py`, `backup-json-schema/agents_agent_loop.py`
- **Content:** Both contain `[BACKUP OF agents/agent_loop.py]`
- **Classification:** SYNTAX INVALID — not valid Python
- **Risk:** Potential import issues if encountered by test discovery
- **Status:** CONFIRMED

### F3-COLLECTION-001: Test Collection Blocked
- **Module:** `agents.agent_loop`
- **Tests Blocked:** 2 of 15 in `tests/test_agent_loop.py`
- **All Other Tests:** Unaffected (13/15 can potentially collect, depending on their own imports)
- **Status:** CONFIRMED

### Conditional Risks (from main audit)
- R1: Recurring import failure on restructure (High)
- R2: Other modules may also be affected if import chain breaks (Medium)
- R3: Backup files may mask real source issues (Medium)

## B. Proposed Remediation

### RF1: Restore Valid `agents/agent_loop.py` Content (Required)

**Minimum required content for `agents/agent_loop.py`:**

Based on the test expectations and historical audit reports, the file must contain at minimum:

1. **AgentLoopError** exception class
2. **AgentLoop** class with:
   - `__init__(self, runtime, max_iterations=5)` — constructor
   - `start(self, task_description)` — begin a new session
   - `resume(self, session_id, approval_id)` — resume from approval
   - `_continue(self, ...)` — internal continuation (called by resume)
   - `_build_system_prompt(self)` — build prompt for LLM
   - `_serialize_tool_result(self, result)` — truncate tool results
   - `_fail(self, error)` — set task to failed state
   - `_result(self, content)` — create result object
   - `_build_decision_schema(self)` — build JSON schema for decisions

3. **Import chain support:** The module may import from:
   - `runtime.agent_runtime`
   - `runtime.tool_registry`
   - `runtime.llm_client`
   - `security.approval`
   - `security.audit`

**Evidence from historical reports:**
- Phase 2 audit: `agents/agent_loop.py` had 471 lines (per `claude-json-schema-final-report.md:292`)
- Methods needing to exist: `start`, `_build_system_prompt`, `_result`, `_fail`, `_serialize_tool_result`
- `_build_decision_schema` was added as a targeted fix (per `single-agent-json-schema-correction-report.md`)

**Verification method (after restoration):**
```bash
# Syntax check
python3 -c "import ast; ast.parse(open('agents/agent_loop.py').read())"

# Import check
python3 -c "from agents.agent_loop import AgentLoop, AgentLoopError"

# Collection check
python3 -m pytest tests/test_agent_loop.py --collect-only

# Run the two resume tests
python3 -m pytest tests/test_agent_loop.py::AgentLoopTests::test_approved_write_executes_then_completes \
    tests/test_agent_loop.py::AgentLoopTests::test_wrong_approval_id_does_not_execute -v
```

**Rollback strategy:**
If the restored file causes new import errors or test failures, the original `[BACKUP OF agents/agent_loop.py]` marker can be restored and the system reverts to the pre-fix state (tests remain NOT_RUN but at least no new errors are introduced).

### RF2: Relocate Backup Marker File

- `backup-json-schema/agents_agent_loop.py` should be moved out of the Python package structure
- Rename to `.txt` or `.json` extension, or place in a non-imported directory
- Ensure it cannot be accidentally imported as a Python module

### RF3: Add `.gitignore` Entry if Needed

- If backup `.py` files are ever generated automatically, add them to `.gitignore`
- Current `.gitignore` already excludes `__pycache__`, `.cache`, etc.
- No backup `.py` files should exist in the `agents/` package directory

## C. Proposed Test Execution

### TC1: Resume Test — Valid Approval

**Goal:** Verify that a valid approval ID causes the executor to proceed and complete the task.

**Prerequisites:**
- `agents/agent_loop.py` restored with valid code (RF1)
- Isolated temporary workspace (per test isolation design)

**Test Command:**
```bash
python3 -m pytest tests/test_agent_loop.py::AgentLoopTests::test_approved_write_executes_then_completes -v
```

**Expected Result:** 
- If logic is correct: PASS (write_handler called, task completed)
- If logic has bugs: FAIL (but at least runs, not NOT_RUN)
- If import still broken: ERROR (import error, should not happen after RF1)

**Sentinel Verification:**
```python
sentinel_calls = []
def sentinel_handler(*args, **kwargs):
    sentinel_calls.append({"called": True})
# After resume, verify:
assert len(sentinel_calls) >= 1  # handler was invoked
```

### TC2: Resume Test — Invalid Approval

**Goal:** Verify that a wrong approval ID is rejected and no execution occurs.

**Prerequisites:**
- `agents/agent_loop.py` restored with valid code (RF1)

**Test Command:**
```bash
python3 -m pytest tests/test_agent_loop.py::AgentLoopTests::test_wrong_approval_id_does_not_execute -v
```

**Expected Result:**
- `AgentLoopError` should be raised (per test expectation)
- `write_handler.assert_not_called()` — no execution
- Session status remains `"waiting_approval"` (per test assertion)

**Error Classification:**
- Expected: `AgentLoopError` with message about invalid approval ID
- Not expected: any other exception type, or no exception

### TC3: Stress Test Timeout — Unit Level

**Goal:** Validate timeout function works in deterministic unit tests.

**Prerequisites:**
- `agents/agent_loop.py` restored (RF1)
- Temporary directory and isolation

**Test Command:**
```bash
python3 -m pytest tests/test_cancellation.py -v -k "timeout"
# Or custom timeout tests in a new module
```

**Expected Result:**
- ExecutionTimeout raised for tasks exceeding timeout
- No timeout for tasks completing within limit
- Consistent results across repetitions

### TC4: Stress Test Timeout — Boundary Level

**Goal:** Check behavior at and near the 30-second boundary.

**Prerequisites:** Same as TC3

**Test Command:** Same as TC3, different test cases

**Expected Result:**
- Graceful cancellation near boundary
- Non-cooperative worker handling
- Correct status reporting

### TC5: Soak Test — Resource Leak Check

**Goal:** Check ketahanan jangka panjang and resource cleanup.

**Prerequisites:** Same as above, running for extended period

**Test Command:**
```bash
# Run many tasks sequentially with timeout
python3 -m pytest tests/ -x --timeout=30 -q 2>&1 | tail -20
# Or custom soak test script
```

**Expected Result:**
- No memory leak accumulation
- Proper cleanup after each task
- Database and audit log remain consistent

### TC6: Regression Tests — Related Modules

**Goal:** Ensure other modules that import from `agents.agent_loop` still work.

**Prerequisites:** `agents/agent_loop.py` fixed (RF1)

**Test Modules to Verify:**
- `runtime/cli.py` — imports `AgentLoop, AgentLoopError`
- `verify_implementation.py` — imports `AgentLoop`
- `verify_changes.py` — imports `AgentLoop`
- `tests/test_json_schema_audit.py` — imports `AgentLoop`
- `tests/test_json_schema_integration.py` — imports `AgentLoop`

**Test Command:**
```bash
python3 -m pytest tests/test_cli.py tests/verify_*.py tests/test_json_schema_*.py -v 2>&1 | tail -30
```

**Expected Result:**
- All previously-failing imports now succeed
- No new import errors
- Existing tests pass (or at least collect and run)

## D. Remaining Single Agent Gates

| Action | Current Permission | Recommendation |
|--------|-------------------|----------------|
| Audit import error | Diizinkan | Selesaikan (RF1) |
| Identifikasi backup | Diizinkan | Selesaikan (RF2) |
| Desain tes resume | Diizinkan | Selesaikan (sudah dibuat) |
| Desain stress test | Diizinkan | Selesaikan (sudah dibuat) |
| Perbaiki source code | Belum diizinkan | Minta persetujuan terpisah |
| Eksekusi resume tests | Belum diizinkan | Minta persetujuan terpisah |
| Eksekusi stress test | Belum diizinkan | Minta persetujuan terpisah |
| Phase 3C | Tidak diizinkan | Tetap ditahan |

**Summary:** Remediation (RF1-RF3) requires owner authorization for source code changes. Test execution (TC1-TC6) also requires separate owner authorization after remediation is complete.

## E. Final Verdict

**PASS WITH WARNINGS**

**Rationale:**
- The import error has been identified and located at `agents/agent_loop.py` line 1
- The backup file classification is confirmed and remediation proposed
- Both resume test isolation designs and timeout stress/soak test designs are complete
- Remediation proposal (RF1-RF3) is documented with evidence and verification methods
- No tests have been executed that carry risk (all designs are read-only proposals)
- The warning reflects that `agents/agent_loop.py` currently contains invalid Python syntax and must be fixed before the two resume tests can run

**Final verdict: PASS WITH WARNINGS** — all six recommendations are complete and documented. The repository has a confirmed import error at `agents/agent_loop.py` that blocks two resume tests. Remediation requires owner-authorized restoration of valid Python code in that file. After restoration, the two resume tests can be collected and executed, and the full test suite can be verified.

**Owner Decision Required:** Authorize the restoration of `agents/agent_loop.py` with valid Python module code (per RF1), and/or authorize the proposed remediation and test execution plan.