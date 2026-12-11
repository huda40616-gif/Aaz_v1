#!/usr/bin/env python3
import os
import sys

project_dir = '/data/data/com.termux/files/home/agentic-ai-zero-pilot-work'

# Step 1: Rename inspect.py to project_inspect.py
src = os.path.join(project_dir, 'inspect.py')
dst = os.path.join(project_dir, 'project_inspect.py')

if os.path.exists(src):
    os.rename(src, dst)
    print("✅ SUCCESS: Renamed inspect.py → project_inspect.py")
else:
    print(f"❌ FAIL: Source file {src} not found")
    sys.exit(1)

# Step 2: Update imports in all 4 files
files_to_update = [
    'runtime/llm_client.py',
    'verify_changes.py',
    'tests/test_agent_runtime_annotation.py',
    'tests/test_local_llm_annotation.py',
]

updated = []
for filename in files_to_update:
    filepath = os.path.join(project_dir, filename)
    if not os.path.exists(filepath):
        print(f"❌ File not found: {filepath}")
        continue
    
    with open(filepath, 'r') as f:
        content = f.read()
    
    new_content = content.replace('import inspect', 'from project_inspect import inspect')
    
    if new_content != content:
        with open(filepath, 'w') as f:
            f.write(new_content)
        updated.append(filename)
        print(f"✅ Updated: {filename}")
    else:
        print(f"~ No change needed: {filename}")

print("\n" + "="*50)
print("FIX COMPLETE. Next steps:")
print("1. Run: python3 -c 'import inspect; print(inspect.__file__)'")
print("2. Verify: inspect.__file__ should point to standard library")
print("2. Run: python -m runtime.cli")
print("="*50)