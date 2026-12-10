# Recommendation 5: 30-Second Stress/Soak Test Timeout Design

## Purpose

Design a staged stress/soak test plan for the 30-second execution timeout feature. The design covers unit, boundary, repetition, soak, and concurrency test levels without executing actual tests.

## Test Timeout Architecture

The timeout mechanism is configured via `execution_timeout_seconds` in `AgentRuntime.__init__()` (default: 30 seconds). The timeout is enforced through `runtime/cancellation.py` which provides `ExecutionTimeout` and `execute_with_token()`.

### Key Components in Timeout Path:

1. **CancellationToken** — checked before each operation (`cancellation.check()`)
2. **AgentRuntime.execution_timeout_seconds** — 30 second default
3. **execute_with_token()** — wrapper that monitors elapsed time
4. **Worker thread** — may be cooperative or non-cooperative
5. **TaskManager** — tracks task state transitions
6. **AgentRuntime** — orchestrates the full path
7. **AuditLogger** — records timeout events
8. **Error handling** — graceful vs. forced termination

## Staged Test Design

### Tier 1: Unit Tests — Deterministic Timeout Validation

**Goal:** Validate that the timeout function works correctly in isolation.

**Durasi:** Terbatas (few seconds each)
**Kriteria:** Deterministik

**Test Cases:**
1. **Operation completes before timeout**
   - Task finishes well within 30 seconds
   - No timeout triggered
   - Status: completed

2. **Operation completes tepat di sekitar batas timeout**
   - Task finishes at ~29.5 seconds (near the boundary)
   - May or may not trigger depending on margin
   - Status: completed or timeout (depending on implementation)

3. **Operation melewati timeout**
   - Task takes > 30 seconds (simulated with sleep)
   - ExecutionTimeout raised
   - Status: timeout or cancelled

**Verification Method:**
```python
# Simulate long-running task
with pytest.raises(ExecutionTimeout):
    execute_with_token(token, timeout=1.0)  # 1 second timeout
    # do_something_slow()
```

### Tier 2: Boundary Tests — Edge Cases

**Goal:** Check behavior at and near the 30-second boundary.

**Durasi:** Terbatas
**Kriteria:** Status benar (correct status reporting)

**Test Cases:**
4. **Graceful cancellation during timeout**
   - Worker receives cancellation request near timeout
   - Cooperative worker exits cleanly
   - Task status: cancellation_pending or cancelled

5. **Non-cooperative worker after timeout**
   - Worker does not respond to cancellation
   - Grace period expires
   - Task status: failed or forced termination

6. **Cancellation successful**
   - CancellationToken requested before timeout elapses
   - Task transitions correctly
   - No timeout triggered

7. **Cancellation gagal**
   - Cancellation requested after timeout already elapses
   - Behavior depends on implementation
   - Audit logs cancellation attempt vs. timeout

### Tier 3: Repetition Tests — Consistency Over Multiple Runs

**Goal:** Ensure no inconsistent timeout behavior over repeated executions.

**Durasi:** Ditentukan Owner (e.g., 10–20 iterations)
**Kriteria:** Tidak ada inkonsistensi

**Test Cases:**
8. **Repeated timeout boundary tests**
   - Run the "operation exceeds timeout" test 10 times
   - All should consistently trigger timeout
   - No random or heisenbug behavior

9. **Repeated before-timeout tests**
   - Run the "operation completes before timeout" test 10 times
   - All should consistently complete
   - No intermittent failures

**Metrics to Track:**
- Pass/fail count per iteration
- Any exceptions outside expected set
- Performance variance (should be minimal for synthetic workloads)

### Tier 4: Soak Tests — Longevity and Resource Leak Detection

**Goal:** Check ketahanan jangka panjang and resource cleanup over extended periods.

**Durasi:** Ditentukan Owner (e.g., 5–10 minutes of continuous operation)
**Kriteria:** Tidak ada resource leak

**Test Cases:**
10. **Continuous task execution**
    - Run many tasks sequentially, each with timeout
    - Monitor memory usage across iterations
    - Verify no leak accumulation

11. **Mixed task types with timeout**
    - Alternate read_file, write_file, other tools
    - Each subject to 30-second timeout
    - Verify all cleanup happens after timeout or completion

12. **Timeout followed by new task**
    - Trigger timeout on a task
    - Immediately start new task
    - Verify state is properly reset
    - No stale state from previous timeout

**Resource Monitoring:**
- Memory before and after test suite
- File descriptors / file handles
- Database connection counts in audit.jsonl and tasks.db
- Any open threads or handles

### Tier 5: Concurrency Tests — Multiple Workers

**Goal:** Check state corruption with multiple workers under timeout.

**Durasi:** Ditentukan Owner
**Kriteria:** Tidak ada state corruption

**Test Cases:**
13. **Multiple workers, single timeout**
    - 3+ workers each running tasks with 30-second timeout
    - Verify no cross-worker state corruption

14. **Shared resource under timeout**
    - Shared TaskManager or audit log accessed by multiple workers
    - Verify no race conditions or data corruption

15. **Worker survives after grace period**
    - Worker thread not terminated immediately
    - After grace period, verify worker status
    - Or verify it was properly terminated

## Recommended Test Parameters

| Tier | Iterations | Duration per Test | Memory Limit | Stop Condition |
|------|-----------|------------------|--------------|----------------|
| Unit | 3 per case | < 5 seconds | < 50 MB | Success or expected exception |
| Boundary | 3 per case | < 10 seconds | < 50 MB | Success or expected exception |
| Repetition | 10 per case | < 30 seconds | < 100 MB | All consistent results |
| Soak | 5–10 min total | N/A | < 150 MB (cumulative) | No leak detected |
| Concurrency | 3 workers, 5 tasks each | < 30 seconds | < 100 MB | No corruption detected |

## Timeout Harness Design

**Core Function:**
```python
def test_timeout_boundary():
    """Test that tasks respect the 30-second timeout."""
    from runtime.cancellation import ExecutionTimeout, execute_with_token
    import time
    
    # Test 1: task completes quickly
    result = execute_with_token(
        CancellationToken(),
        timeout=30.0,
        target=lambda: "quick completion"
    )
    assert result == "quick completion"
    
    # Test 2: task exceeds timeout
    called = False
    try:
        execute_with_token(
            CancellationToken(),
            timeout=0.5,  # half-second timeout
            target=lambda: time.sleep(5)  # 5-second sleep
        )
    except ExecutionTimeout:
        called = True
    assert called, "ExecutionTimeout not raised for over-limit task"
```

**Cancellation Flow:**
```python
def test_cancellation_flow():
    from runtime.cancellation import CancellationToken, CancellationRequested, ExecutionTimeout
    
    token = CancellationToken()
    
    # Test cancellation before timeout
    result = execute_with_token(
        token,
        timeout=30.0,
        target=lambda: time.sleep(10)
    )
    # Should either complete if sleep is short enough, or be cancelled
    
    # Test explicit cancellation
    # token.request_cancellation()  # if available
```

## Abort and Recovery Conditions

**Abort Conditions (stop test immediately):**
- Memory usage exceeds defined limit (e.g., 150 MB cumulative)
- Unexpected exceptions outside the test scope
- Test hangs (no progress for > 2x expected duration)
- Database or audit log becomes corrupted

**Recovery Conditions (test can continue):**
- Transient timeout on individual task (expected, tested separately)
- Worker cooperative exit (expected)
- Audit log rotation (expected behavior)
- Temporary file cleanup (expected)

## Detection of Leftover Threads

**Method:** After test completion, check for:
1. `threading.active_count()` — should not exceed expected count + 1
2. `threading.enumerate()` — verify no unexpected worker threads
3. Process-level check — any subprocesses still running from test

**Fail Closed:** If any leftover threads detected, test reports failure for "resource cleanup" criterion.

## Database and Audit Log Isolation

**Design Principle:** Each test tier uses isolated temporary resources:
- Temporary database file (auto-deleted after test)
- Temporary audit log file (auto-deleted after test)
- No side effects persist to production data

**Verification:**
- Before test: verify no audit.jsonl or tasks.db at baseline
- After test: verify temporary files exist (as expected) and cleanup occurred
- Verify no files written outside the temporary directory

## Final Verdict for Design

This design is **PASS** — provides a comprehensive, staged approach to testing the 30-second timeout across all implementation layers. No tests are executed; only designs are proposed. The design is independent of the `agents/agent_loop.py` import error once that module is fixed.

**Owner Authorization Required:** The design can be documented without owner authorization. Actual test execution would require `agents/agent_loop.py` to be fixed first (per RF1), and execution may require separate owner approval based on the proposal in Recommendation 6.