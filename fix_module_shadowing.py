#!/usr/bin/env python3
"""Fix Python module shadowing by renaming inspect.py to audit_event_inspector.py."""
import os
import sys
import shutil

project_dir = '/data/data/com.termux/files/home/agentic-ai-zero-pilot-work'

print("=" * 60)
print("FIXING PYTHON MODULE SHADOWING")
print("=" * 60)

# Step 1: Check current state
inspect_py = os.path.join(project_dir, 'inspect.py')
audit_event_inspector_py = os.path.join(project_dir, 'audit_event_inspector.py')

print(f"\n1. Checking current state:")
print(f"   inspect.py exists: {os.path.exists(inspect_py)}")
print(f"   audit_event_inspector.py exists: {os.path.exists(audit_event_inspector_py)}")

# Step 2: Rename inspect.py to audit_event_inspector.py
if os.path.exists(inspect_py) and not os.path.exists(audit_event_inspector_py):
    try:
        os.rename(inspect_py, audit_event_inspector_py)
        print(f"\n2. Renamed inspect.py -> audit_event_inspector.py: SUCCESS")
    except Exception as e:
        print(f"\n2. Renename FAILED: {e}")
        sys.exit(1)
else:
    if os.path.exists(audit_event_inspector_py):
        print(f"\n2. audit_event_inspector.py already exists, inspect.py rename skipped")
    else:
        print(f"\n2. inspect.py not found, nothing to rename")
        sys.exit(0)

# Step 3: Verify the rename
print(f"\n3. Verifying rename:")
print(f"   inspect.py exists: {os.path.exists(inspect_py)}")
print(f"   audit_event_inspector.py exists: {os.path.exists(audit_event_inspector_py)}")

# Step 4: Verify standard library inspect is now resolvable
print(f"\n4. Testing standard library inspect resolution:")
import subprocess
result = subprocess.run(
    ['python3', '-c', 'import inspect; print(inspect.__file__); print("SIGNATURE:", hasattr(inspect, "signature"))'],
    capture_output=True, text=True, cwd=project_dir
)
print(f"   stdout: {result.stdout.strip()}")
print(f"   stderr: {result.stderr.strip()}")
print(f"   return code: {result.returncode}")

# Also test other imports
result2 = subprocess.run(
    ['python3', '-c', 'import dataclasses; print("dataclasses OK")',
     'python3 -c', 'import runtime.config; print("runtime.config OK")',
     'python3 -c', 'import providers.factory; print("providers.factory OK")',
     'python3 -c', 'import runtime.llm_client; print("runtime.llm_client OK")'],
    capture_output=True, text=True, cwd=project_dir
)
print(f"   Other imports: {result2.stdout.strip()}")

# Step 5: Test runtime startup
result3 = subprocess.run(
    ['python3', '-m', 'runtime.cli'],
    capture_output=True, text=True, cwd=project_dir,
    timeout=30
)
print(f"\n5. Runtime CLI startup:")
print(f"   exit code: {result3.returncode}")
print(f"   first 200 chars of output: {result3.stdout[:200]}")
if result3.stderr:
    print(f"   stderr: {result3.stderr[:200]}")

print("\n" + "=" * 60)
print("FIX COMPLETE")
print("=" * 60)