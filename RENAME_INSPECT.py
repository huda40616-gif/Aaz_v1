#!/usr/bin/env python3
import os
import shutil

# Rename inspect.py to project_inspect.py
src = '/data/data/com.termux/files/home/agentic-ai-zero-pilot-work/inspect.py'
dst = '/data/data/com.termux/files/home/agentic-ai-zero-pilot-work/project_inspect.py'

if os.path.exists(src):
    shutil.move(src, dst)
    print(f"Renamed {src} to {dst}")
else:
    print(f"Source file {src} does not exist")

# Verify
if os.path.exists(dst):
    print("Destination file exists: OK")
else:
    print("Destination file does not exist: FAIL")

if os.path.exists(src):
    print("Source file still exists: FAIL (should be renamed)")
else:
    print("Source file removed: OK")