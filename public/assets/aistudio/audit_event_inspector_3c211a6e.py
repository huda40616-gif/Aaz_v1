#!/usr/bin/env python3
import json
with open('/data/data/com.termux/files/home/agentic-ai-zero-pilot-work/logs/audit.jsonl') as f:
    lines = f.readlines()
e1 = json.loads(lines[0])
e2 = json.loads(lines[1])
print('Event 0 keys:', sorted(e1.keys()))
print('Event 1 keys:', sorted(e2.keys()))
ctx_fields = ['task_id', 'target_id', 'approval_id', 'evidence_id', 'gate_id', 'agent_id']
for f in ctx_fields:
    e1_has = f in e1
    e2_has = f in e2
    print(f'Event 0 {f}: {e1_has}')
    print(f'Event 1 {f}: {e2_has}')
print(f'Event 0 hash: {"hash" in e1}')
print(f'Event 1 hash: {"hash" in e2}')
print(f'Event 0 entry_hash: {"entry_hash" in e1}')
print(f'Event 1 entry_hash: {"entry_hash" in e2}')
print(f'Event 0 prev_hash: {"prev_hash" in e1}')
print(f'Event 1 prev_hash: {"prev_hash" in e2}')
