#!/usr/bin/env python3
import sys
sys.path.insert(0, '.')
from runtime.agent_runtime import AgentRuntime

try:
    runtime = AgentRuntime()
    print("AgentRuntime initialized successfully!")
    print(f"Audit initialized: {runtime.audit is not None}")
except Exception as e:
    print(f"Failed: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
