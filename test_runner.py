#!/usr/bin/env python3
import sys
import os

# Add project root to path
os.chdir('/data/data/com.termux/files/home/agentic-ai-zero')
sys.path.insert(0, '/data/data/com.termux/files/home/agentic-ai-zero')

# Run pytest
import subprocess
result = subprocess.run(
    [sys.executable, '-m', 'pytest', 'tests/test_smart_router.py', '-v'],
    capture_output=True,
    text=True,
)

print("STDOUT:", result.stdout)
print("STDERR:", result.stderr)
print("Return code:", result.returncode)
sys.exit(result.returncode)