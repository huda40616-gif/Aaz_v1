#!/usr/bin/env python3
import sys
sys.path.insert(0, '/data/data/com.termux/files/home/agentic-ai-zero-pilot-work')
from pathlib import Path
from security.audit import AuditLogger

log_path = Path('/data/data/com.termux/files/home/agentic-ai-zero-pilot-work/logs/audit.jsonl')
logger = AuditLogger(log_path)
events = logger.read_events(include_rotated=True)
print(f'Total events loaded: {len(events)}')
print(f'First 5 events:')
for i, e in enumerate(events[:5]):
    print(f'  event[{i}]: keys={list(e.keys())}, sequence={e.get("sequence", "MISSING")}')
