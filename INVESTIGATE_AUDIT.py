#!/usr/bin/env python3
"""Investigate the audit integrity issue."""
import json
import sys
from pathlib import Path

# Read the audit log
log_path = Path('logs/audit.jsonl')
with open(log_path, 'r') as f:
    lines = f.readlines()

print(f"Total lines in audit.log: {len(lines)}")
print()

# Check first few events for sequence field
for i, line in enumerate(lines[:10]):
    line = line.strip()
    if not line:
        continue
    try:
        event = json.loads(line)
        has_sequence = 'sequence' in event
        has_timestamp = 'timestamp' in event
        print(f"event[{i}]: has_sequence={has_sequence}, keys={list(event.keys())[:8]}")
    except json.JSONDecodeError as e:
        print(f"event[{i}]: JSON parse error: {e}")

print()
print("Root cause analysis:")
print("The verify_event_chain() function at security/audit.py line 115-123")
print("expects every event to have a 'sequence' field (integer).")
print("But the existing audit.jsonl events (written before this feature")
print("was added, or from a different code path) do NOT have 'sequence' fields.")
print()
print("When _load_tail() calls verify_event_chain(), it fails because")
print("sequence = event.get('sequence') returns None, which fails the")
print("isinstance check: not isinstance(None, int) is True, so it reports")
print("'event[{index}] sequence tidak valid' and sets tampered=True.")
print()
print("This causes _load_tail() to raise AuditIntegrityError at line 568-571.")
print("Which causes AgentRuntime.__init() to fail at line 67.")
print()
print("The fix must handle legacy audit logs that don't have sequence fields.")
