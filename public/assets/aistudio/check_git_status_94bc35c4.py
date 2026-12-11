#!/usr/bin/env python3
import subprocess

result = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd="/data/data/com.termux/files/home/agentic-ai-zero")
print("STDOUT:")
print(result.stdout)
print("STDERR:")
print(result.stderr)
print("Return code:", result.returncode)