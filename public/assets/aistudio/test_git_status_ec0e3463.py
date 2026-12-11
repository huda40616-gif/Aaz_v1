import subprocess
result = subprocess.run(['git', 'status'], capture_output=True, text=True, cwd='/data/data/com.termux/files/home/agentic-ai-zero')
print("=== Git Status ===")
print(result.stdout)
print("=== Git Diff ===")
print(result.stderr)