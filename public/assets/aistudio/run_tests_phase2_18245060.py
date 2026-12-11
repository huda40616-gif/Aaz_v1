#!/usr/bin/env python3
"""Run Phase 2 test suite and capture results."""
import sys
import os
import subprocess

os.chdir('/data/data/com.termux/files/home/agentic-ai-zero')

# Use subprocess to run the test
print("=" * 60)
print("RUNNING PHASE 2 TESTS")
print("=" * 60)

# First check if pytest is available
result = subprocess.run([sys.executable, "-c", "import pytest; print(pytest.__version__)"], capture_output=True, text=True)
print(f"Pytest version: {result.stdout.strip()}")

# Run the smart router tests
print("\nRunning tests/test_smart_router.py...")
result = subprocess.run(
    [sys.executable, "-m", "pytest", "tests/test_smart_router.py", "-v", "--tb=short"],
    capture_output=True,
    text=True,
    timeout=120,
)

print("STDOUT:")
print(result.stdout)
print("STDERR:")
print(result.stderr)
print(f"Return code: {result.returncode}")

# Also run provider integration tests if they exist
print("\n" + "=" * 60)
print("Running tests/test_provider_integration.py...")
result2 = subprocess.run(
    [sys.executable, "-m", "pytest", "tests/test_provider_integration.py", "-v", "--tb=short"],
    capture_output=True,
    text=True,
    timeout=120,
)

print("STDOUT:")
print(result2.stdout)
print("STDERR:")
print(result2.stderr)
print(f"Return code: {result2.returncode}")

# Check git status
print("\n" + "=" * 60)
print("GIT STATUS (checking for file changes):")
git_result = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True)
print(git_result.stdout if git_result.stdout else "No changes")

print("\n" + "=" * 60)
print("PHASE 2 TEST EXECUTION COMPLETE")
print("=" * 60)