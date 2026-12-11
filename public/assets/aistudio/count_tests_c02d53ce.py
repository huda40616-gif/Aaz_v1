import re
import os

project_root = "/data/data/com.termux/files/home/agentic-ai-zero"
test_dir = os.path.join(project_root, "tests")

print("Counting test functions in Phase 2 test modules:\n")

# test_smart_router.py
path = os.path.join(test_dir, "test_smart_router.py")
with open(path) as f:
    content = f.read()
funcs = re.findall(r'def (test_\w+)', content)
print(f"test_smart_router.py: {len(funcs)} test functions")
for f in funcs[:20]:
    print(f"  - {f}")
if len(funcs) > 20:
    print(f"  ... and {len(funcs) - 20} more")

# test_provider_registry.py
path = os.path.join(test_dir, "test_provider_registry.py")
with open(path) as f:
    content = f.read()
funcs = re.findall(r'def (test_\w+)', content)
print(f"\ntest_provider_registry.py: {len(funcs)} test functions")
for f in funcs[:20]:
    print(f"  - {f}")
if len(funcs) > 20:
    print(f"  ... and {len(funcs) - 20} more")

# test_health_monitor.py
path = os.path.join(test_dir, "test_health_monitor.py")
with open(path) as f:
    content = f.read()
funcs = re.findall(r'def (test_\w+)', content)
print(f"\ntest_health_monitor.py: {len(funcs)} test functions")
for f in funcs[:20]:
    print(f"  - {f}")
if len(funcs) > 20:
    print(f"  ... and {len(funcs) - 20} more")

# Total
total = len(funcs) if 'funcs' in dir() else 0
# Actually re-count properly
all_funcs = []
for fname in os.listdir(test_dir):
    if fname.startswith("test_") and fname.endswith(".py"):
        with open(os.path.join(test_dir, fname)) as f:
            content = f.read()
        funcs = re.findall(r'def (test_\w+)', content)
        all_funcs.append((fname, len(funcs)))
        print(f"\n{fname}: {len(funcs)} test functions")

print(f"\n=== TOTAL across all Phase 2 test modules ===")
total = sum(f for _, f in all_funcs)
print(f"Total test functions: {total}")