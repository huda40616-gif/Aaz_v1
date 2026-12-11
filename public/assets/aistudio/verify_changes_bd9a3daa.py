#!/usr/bin/env python3
import sys
sys.path.insert(0, '.')

# Test 1: Import all modified modules
from runtime.llm_client import LLMClient
from providers.local_llm import LocalLLMProvider
from agents.agent_loop import AgentLoop
from runtime.agent_runtime import AgentRuntime
print('All imports successful')

# Test 2: Check that response_format parameter is accepted
import inspect
sig = inspect.signature(LLMClient.complete)
params = list(sig.parameters.keys())
print(f'LLMClient.complete parameters: {params}')
assert 'response_format' in params, 'response_format not in LLMClient.complete'

sig2 = inspect.signature(AgentRuntime.ask)
params2 = list(sig2.parameters.keys())
print(f'AgentRuntime.ask parameters: {params2}')
assert 'response_format' in params2, 'response_format not in AgentRuntime.ask'

sig3 = inspect.signature(LocalLLMProvider.complete)
params3 = list(sig3.parameters.keys())
print(f'LocalLLMProvider.complete parameters: {params3}')
assert 'response_format' in params3, 'response_format not in LocalLLMProvider.complete'

print('All parameter checks passed')