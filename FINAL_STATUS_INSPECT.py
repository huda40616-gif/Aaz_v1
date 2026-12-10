#!/usr/bin/env python3
"""Final status check for inspect module shadowing fix."""
import sys
import os

project_dir = '/data/data/com.termux/files/home/agentic-ai-zero-pilot-work'

# Check if project_inspect.py exists (rename was done)
renamed = os.path.exists(os.path.join(project_dir, 'project_inspect.py'))
original = os.path.exists(os.path.join(project_dir, 'inspect.py'))

print(f"project_inspect.py exists: {renamed}")
print(f"inspect.py still exists: {original}")

# Test standard library import (from outside project context)
# We'll test by temporarily removing project dir from consideration
import importlib.util

# Check if we can import inspect from standard library location
stdlib_inspect_path = os.path.dirname(os.__file__)
stdlib_inspect = os.path.join(stdlib_inspect_path, 'inspect.py')
print(f"Standard library inspect.py exists: {os.path.exists(stdlib_inspect_path)}")

# List current directory inspect files
dir_inspect = os.path.join(project_dir, 'inspect.py')
dir_project_inspect = os.path.join(project_dir, 'project_inspect.py')
print(f"Project inspect.py exists: {os.path.exists(dir_inspect)}")
print(f"Project project_inspect.py exists: {os.path.exists(dir_project_inspect)}")

# Check the 4 import files for their current state
import files = [
    'runtime/llm_client.py',
    'verify_changes.py', 
    'tests/test_agent_runtime_annotation.py',
    'tests/test_local_llm_annotation.py'
]

print("\nImport file states:")
for f in import_files:
    filepath = os.path.join(project_dir, f)
    if os.path.exists(filepath):
        with open(filepath, 'r') as fh:
            content = fh.read()
        has_old = 'import inspect' in content
        has_new = 'from project_inspect import inspect' in content
        print(f"  {f}: old_import={has_old}, new_import={has_new}")