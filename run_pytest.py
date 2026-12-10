import subprocess
import sys

result = subprocess.run(
    [sys.executable, "-m", "pytest", "tests/test_smart_router.py", "-v"],
    cwd="/data/data/com.termux/files/home/agentic-ai-zero",
    capture_output=True,
    text=True,
)

print("STDOUT:")
print(result.stdout)
print("STDERR:")
print(result.stderr)
print("Return code:", result.returncode)