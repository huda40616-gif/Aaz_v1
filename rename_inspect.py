#!/usr/bin/env python3
"""Rename inspect.py to audit_event_inspector.py to resolve module shadowing."""
import os
import sys

project_dir = '/data/data/com.termux/files/home/agentic-ai-zero-pilot-work'
src = os.path.join(project_dir, 'inspect.py')
dst = os.path.join(project_dir, 'audit_event_inspector.py')

if not os.path.exists(src):
    print(f"❌ FAIL: Source file {src} not found")
    sys.exit(1)

try:
    os.rename(src, dst)
    print(f"✅ SUCCESS: Renamed {src} -> {dst}")
except Exception as e:
    print(f"❌ FAIL: Error renaming file: {e}")
    sys.exit(1)