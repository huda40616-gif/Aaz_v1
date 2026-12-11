#!/usr/bin/env python3
"""Fix inspect module shadowing by renaming and updating imports."""
import os
import sys

project_dir = '/data/data/com.termux/files/home/agentic-ai-zero-pilot-work'
errors = []
successes = []

# Step 1: Rename inspect.py to project_inspect.py
src = os.path.join(project_dir, 'inspect.py')
dst = os.path.join(project_dir, 'project_inspect.py')

try:
    if os.path.exists(src):
        os.rename(src, dst)
        successes.append(f"Renamed {src} -> {dst}")
        print(f"✅ Renamed inspect.py -> project_inspect.py")
    else:
        msg = f"❌ FAIL: Source file {src} not found"
        errors.append(msg)
        print(msg)
except Exception as e:
    msg = f"❌ FAIL: Error renaming file: {e}"
    errors.append(msg)
    print(msg)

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
        msg = f"❌ FAIL: File not found: {filepath}"
        errors.append(msg)
        print(msg)
        continue
    
    try:
        with open(filepath, 'r') as f:
            content = f.read()
        
        # Replace 'import inspect' with 'from project_inspect import inspect'
        new_content = content.replace('import inspect', 'from project_inspect import inspect')
        
        if new_content != content:
            with open(filepath, 'w') as f:
                f.write(new_content)
            successes.append(f"Updated {filename}")
            print(f"✅ Updated: {filename}")
        else:
            # Check if it already has the new import
            if 'from project_inspect import inspect' in content:
                successes.append(f"Already updated: {filename}")
                print(f"✅ Already updated: {filename}")
            else:
                # Check if it has the old import
                if 'import inspect' in content:
                    msg = f"❌ FAIL: Could not replace import in {filename}"
                    errors.append(msg)
                    print(msg)
                else:
                    msg = f"~ No change needed: {filename}"
                    print(msg)
    except Exception as e:
        msg = f"❌ FAIL: Error updating {filename}: {e}"
        errors.append(msg)
        print(msg)

print("\n" + "="*50)
print(f"SUCCESS: {len(successes)} operations completed")
print(f"ERRORS: {len(errors)}")
if errors:
    print("\nErrors:")
    for e in errors:
        print(f"  - {e}")
print("="*50)

# Final verification attempt
print("\n" + "="*50)
print("VERIFICATION:")
print("="*50)

# Test 1: Check if project_inspect.py exists
proj_inspect = os.path.exists(os.path.join(project_dir, 'project_inspect.py'))
orig_inspect = os.path.exists(os.path.join(project_dir, 'inspect.py'))
print(f"project_inspect.py exists: {proj_inspect}")
print(f"inspect.py still exists: {orig_inspect}")

# Test 2: Try importing from standard library
try:
    import inspect
    inspect_path = inspect.__file__
    print(f"inspect.__file__: {inspect_path}")
    has_sig = hasattr(inspect, 'signature')
    print(f"hasattr(signature): {has_sig}")
except Exception as e:
    print(f"Import error: {e}")

# Test 3: Try other imports
for mod_name in ['dataclasses', 'runtime.config', 'providers.factory', 'runtime.llm_client']:
    try:
        __import__(mod_name)
        print(f"{mod_name}: OK")
    except Exception as e:
        print(f"{mod_name}: ERROR - {e}")