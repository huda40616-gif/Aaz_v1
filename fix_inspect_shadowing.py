#!/usr/bin/env python3
"""Fix inspect module shadowing by renaming project module and updating imports."""
import os
import sys

project_dir = '/data/data/com.termux/files/home/agentic-ai-zero-pilot-work'

# Step 1: Rename inspect.py to project_inspect.py
src = os.path.join(project_dir, 'inspect.py')
dst = os.path.join(project_dir, 'project_inspect.py')

if os.path.exists(src):
    os.rename(src, dst)
    print(f"✅ Renamed {src} → {dst}")
else:
    print(f"❌ Source file {src} not found")
    sys.exit(1)

# Step 2: Update imports in all 4 files
files_to_update = [
    'runtime/llm_client.py',
    'verify_changes.py',
    'tests/test_agent_runtime_annotation.py',
    'tests/test_local_llm_annotation.py',
]

for filename in files_to_update:
    filepath = os.path.join(project_dir, filename)
    if not os.path.exists(filepath):
        print(f"❌ File not found: {filepath}")
        continue
    
    with open(filepath, 'r') as f:
        content = f.read()
    
    # Replace 'import inspect' with 'from project_inspect import inspect'
    new_content = content.replace('import inspect', 'from project_inspect import inspect')
    
    if new_content != content:
        with open(filepath, 'w') as f:
            f.write(new_content)
        print(f"✅ Updated {filename}")
    else:
        print(f"~ No change needed for {filename}")

print("\n✅ Fix complete. Please re-run: python -m runtime.cli")