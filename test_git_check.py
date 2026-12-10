import json
import subprocess
import os

# Get git status
result = subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True, cwd='/data/data/com.termux/files/home/agentic-ai-zero')
untracked = []
modified = []
for line in result.stdout.strip().split('\n'):
    if line:
        status, path = line.split(None, 1) if ' ' in line else (line[0], line[1:])
        if status == 'M':
            modified.append(path)
        elif status == '?':
            untracked.append(path)

print("=== Modified files ===")
for f in modified:
    print(f"  M {f}")
print("=== Untracked files ===")
for f in untracked:
    print(f"  ? {f}")

# Get diff for modified files
for f in modified:
    result2 = subprocess.run(['git', 'diff', f], capture_output=True, text=True, cwd='/data/data/com.termux/files/home/agentic-ai-zero')
    print(f"\n=== Diff for {f} ===")
    print(result2.stdout[:2000] if result2.stdout else "(no diff)")