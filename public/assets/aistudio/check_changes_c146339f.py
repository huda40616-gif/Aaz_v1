import subprocess
result = subprocess.run(['git', 'diff', '--stat'], capture_output=True, text=True, cwd='/data/data/com.termux/files/home/agentic-ai-zero')
print("=== Git Diff Stat ===")
print(result.stdout)
result2 = subprocess.run(['git', 'status', '--short'], capture_output=True, text=True, cwd='/data/data/com.termux/files/home/agentic-ai-zero')
print("=== Git Status ===")
print(result2.stdout)