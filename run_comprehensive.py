#!/usr/bin/env python3
import subprocess
import sys

result = subprocess.run(
    [sys.executable, "comprehensive_test.py"],
    cwd="/data/data/com.termux/files/home/agentic-ai-zero",
    capture_output=True,
    text=True,
)

print("STDOUT:", result.stdout)
print("STDERR:", result.stderr)
print("Return code:", result.returncode)
sys.exit(result.returncode)