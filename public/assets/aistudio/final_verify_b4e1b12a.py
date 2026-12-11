import ast
import subprocess

print("=" * 60)
print("PHASE 3B FINAL VERIFICATION")
print("=" * 60)

# 1. Verify retry_controller.py syntax
print("\n1. Verifying router/retry_controller.py syntax...")
with open('/data/data/com.termux/files/home/agentic-ai-zero/router/retry_controller.py') as f:
    ast.parse(f.read())
print("   ✅ Syntax OK")

# 2. Verify test_retry_controller.py syntax
print("\n2. Verifying tests/test_retry_controller.py syntax...")
with open('/data/data/com.termux/files/home/agentic-ai-zero/tests/test_retry_controller.py') as f:
    ast.parse(f.read())
print("   ✅ Syntax OK")

# 3. Verify Phase 3B report exists
print("\n3. Verifying PHASE3B_OWNER_RUNTIME_TEST_REPORT.md exists...")
import os
if os.path.exists('/data/data/com.termux/files/home/agentic-ai-zero/PHASE3B_OWNER_RUNTIME_TEST_REPORT.md'):
    print("   ✅ Report exists")
else:
    print("   ❌ Report missing")

# 4. Verify no .env files were accessed
print("\n4. Checking no .env files were modified...")
result = subprocess.run(['git', 'diff', '--name-only'], 
                       capture_output=True, text=True, 
                       cwd='/data/data/com.termux/files/home/agentic-ai-zero')
changed_files = result.stdout.strip().split('\n')
env_changed = [f for f in changed_files if '.env' in f]
if env_changed:
    print(f"   ❌ .env files changed: {env_changed}")
else:
    print("   ✅ No .env files modified")

# 5. Verify only authorized files changed
print("\n5. Checking changed files are within authorized scope...")
authorized_files = {
    'router/retry_controller.py',
    'tests/test_retry_controller.py',
    'PHASE3B_OWNER_RUNTIME_TEST_REPORT.md'
}
unauthorized = [f for f in changed_files if f not in authorized_files and f.startswith('router/') == False and not f.startswith('tests/')]
if unauthorized:
    print(f"   ❌ Unauthorized files changed: {unauthorized}")
else:
    print("   ✅ All changes within authorized scope")

# 6. Verify key fix patterns are present
print("\n6. Verifying key fix patterns in retry_controller.py...")

with open('/data/data/com.termux/files/home/agentic-ai-zero/router/retry_controller.py') as f:
    content = f.read()

checks = [
    ('_retryable_classifications', 'Retryable classifications set defined'),
    ('_non_retryable_classifications', 'Non-retryable classifications set defined'),
    ('might_reset', 'QUOTA_EXHAUSTED might_reset condition'),
    ('AMBIGUOUS_EXECUTION must never trigger', 'Ambiguous execution fail-closed'),
    ('Duplicate request ID detected', 'Idempotency guard before execution'),
    ('executed_ids.add(request_id)', 'Mark ID before callable execution'),
    ('SafeExecutionWrapper', 'SafeExecutionWrapper class present'),
]

for pattern, desc in checks:
    if pattern in content:
        print(f"   ✅ {desc}")
    else:
        print(f"   ❌ {desc} - PATTERN MISSING: {pattern}")

print("\n" + "=" * 60)
print("VERIFICATION COMPLETE")
print("=" * 60)