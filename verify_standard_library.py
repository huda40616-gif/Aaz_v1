#!/usr/bin/env python3
"""Verify standard library inspect resolves after rename."""
import subprocess
import sys

project_dir = '/data/data/com.termux/files/home/agentic-ai-zero-pilot-work'

# Test 1: inspect module resolution
print("=" * 60)
print("TEST 1: Standard library inspect resolution")
print("=" * 60)
result = subprocess.run(
    [sys.executable, '-c', 'import inspect; print(inspect.__file__); print("SIGNATURE:", hasattr(inspect, "signature"))'],
    capture_output=True, text=True, cwd=project_dir
)
print(f"stdout: {result.stdout.strip()}")
print(f"stderr: {result.stderr.strip()}")
print(f"returncode: {result.returncode}")
if result.returncode == 0:
    has_stdlib = 'site-packages' in result.stdout or 'lib/python' in result.stdout
    has_sig = 'SIGNATURE: True' in result.stdout
    print(f"Uses standard library: {has_stdlib}")
    print(f"inspect.signature available: {has_sig}")

# Test 2: Other imports
print("\n" + "=" * 60)
print("TEST 2: Other required imports")
print("=" * 60)
for mod in ['dataclasses', 'runtime.config', 'providers.factory', 'runtime.llm_client']:
    result = subprocess.run(
        [sys.executable, '-c', f'import {mod}; print(f"{mod} OK")'],
        capture_output=True, text=True, cwd=project_dir
    )
    print(f"{mod}: {result.stdout.strip()} | rc={result.returncode}")

# Test 3: Runtime CLI startup
print("\n" + "=" * 60)
print("TEST 3: Runtime CLI startup")
print("=" * 60)
result = subprocess.run(
    [sys.executable, '-m', 'runtime.cli'],
    capture_output=True, text=True, cwd=project_dir,
    timeout=60
)
print(f"exit code: {result.returncode}")
print(f"stdout first 300 chars: {result.stdout[:300]}")
if result.stderr:
    print(f"stderr first 300 chars: {result.stderr[:300]}")