#!/usr/bin/env python3
"""Verify the JSON Schema integration implementation."""
import sys
sys.path.insert(0, '.')

errors = []
success = []

# 1. Check LLMClient.complete has response_format parameter
try:
    from runtime.llm_client import LLMClient
    import inspect
    sig = inspect.signature(LLMClient.complete)
    params = list(sig.parameters.keys())
    if 'response_format' in params:
        success.append('LLMClient.complete: response_format parameter present')
    else:
        errors.append('LLMClient.complete: MISSING response_format parameter')
    if sig.parameters['response_format'].default is None:
        success.append('LLMClient.complete: response_format default is None')
    else:
        errors.append('LLMClient.complete: response_format default is not None')
except Exception as e:
    errors.append(f'LLMClient.import or inspection failed: {e}')

# 2. Check AgentRuntime.ask has response_format parameter
try:
    from runtime.agent_runtime import AgentRuntime
    sig = inspect = __import__('inspect').signature(AgentRuntime.ask)
    params = list(sig.parameters.keys())
    if 'response_format' in params:
        success.append('AgentRuntime.ask: response_format parameter present')
    else:
        errors.append('AgentRuntime.ask: MISSING response_format parameter')
    if sig.parameters['response_format'].default is None:
        success.append('AgentRuntime.ask: response_format default is None')
    else:
        errors.append('AgentRuntime.ask: response_format default is not None')
except Exception as e:
    errors.append(f'AgentRuntime.import or inspection failed: {e}')

# 3. Check LocalLLMProvider.complete has response_format parameter
try:
    from providers.local_llm import LocalLLMProvider
    sig = inspect.signature(LocalLLMProvider.complete)
    params = list(sig.parameters.keys())
    if 'response_format' in params:
        success.append('LocalLLMProvider.complete: response_format parameter present')
    else:
        errors.append('LocalLLMProvider.complete: MISSING response_format parameter')
    if sig.parameters['response_format'].default is None:
        success.append('LocalLLMProvider.complete: response_format default is None')
    else:
        errors.append('LocalLLMProvider.complete: response_format default is not None')
except Exception as e:
    errors.append(f'LocalLLMProvider.import or inspection failed: {e}')

# 4. Check AgentLoop._build_decision_schema method
try:
    from agents.agent_loop import AgentLoop
    loop = AgentLoop()
    # Test with empty registry
    schema = loop._build_decision_schema(registered_tools=[])
    if isinstance(schema, dict):
        success.append('AgentLoop._build_decision_schema: returns dict with empty registry')
    else:
        errors.append('AgentLoop._build_decision_schema: does not return dict')
    
    # Verify schema structure
    if isinstance(schema, dict):
        if schema.get('type') == 'object':
            success.append('AgentLoop._build_decision_schema: schema type is object')
        else:
            errors.append('AgentLoop._build_decision_schema: schema type is not object')
        
        if 'properties' in schema:
            success.append('AgentLoop._build_decision_schema: schema has properties')
        else:
            errors.append('AgentLoop._build_decision_schema: schema missing properties')
        
        if 'final' in schema.get('properties', {}):
            success.append('AgentLoop._build_decision_schema: schema has final property')
        else:
            errors.append('AgentLoop._build_decision_schema: schema missing final property')
        
        if schema.get('additionalProperties') == False:
            success.append('AgentLoop._build_decision_schema: additionalProperties is False')
        else:
            errors.append('AgentLoop._build_decision_schema: additionalProperties is not False')
except Exception as e:
    errors.append(f'AgentLoop._build_decision_schema failed: {e}')

# 5. Check that DecisionParser still works correctly
try:
    from security.decision_parser import DecisionParser
    parser = DecisionParser()
    
    # Test valid final
    try:
        result = parser.parse('{"final":"Halo pengguna"}', ["read_file"])
        if result.kind == "final":
            success.append('DecisionParser: valid final accepted')
        else:
            errors.append('DecisionParser: valid final not accepted (wrong kind)')
    except Exception as e:
        errors.append(f'DecisionParser: valid final test failed: {e}')
    
    # Test valid tool
    try:
        result = parser.parse('{"tool":"read_file","arguments":{"path":"x"}}', ["read_file"])
        if result.kind == "tool":
            success.append('DecisionParser: valid tool accepted')
        else:
            errors.append('DecisionParser: valid tool not accepted (wrong kind)')
    except Exception as e:
        errors.append(f'DecisionParser: valid tool test failed: {e}')
    
    # Test unknown tool rejected
    from security.json_parser import JSONParserError
    try:
        parser.parse('{"tool":"delete_file","arguments":{}}', ["read_file"])
        errors.append('DecisionParser: should have rejected unknown tool')
    except JSONParserError:
        success.append('DecisionParser: unknown tool correctly rejected')
    except Exception as e:
        errors.append(f'DecisionParser: unexpected error rejecting unknown tool: {e}')
    
    # Test extra root key rejected
    try:
        parser.parse('{"final":"OK","extra":true}', ["read_file"])
        errors.append('DecisionParser: should have rejected extra root key')
    except JSONParserError:
        success.append('DecisionParser: extra root key correctly rejected')
    except Exception as e:
        errors.append(f'DecisionParser: unexpected error rejecting extra key: {e}')
        
except Exception as e:
    errors.append(f'DecisionParser test failed: {e}')

# 6. Check PolicyEngine still works
try:
    from security.policy import PolicyEngine
    policy = PolicyEngine()
    
    # Test read allowed
    result = policy.evaluate("read_file", {"path": "/tmp/a.txt"}, ["read_file"])
    if result.decision == PolicyDecision.ALLOW:
        success.append('PolicyEngine: read_file allowed')
    else:
        errors.append('PolicyEngine: read_file should be allowed')
    
    # Test write requires approval
    result2 = policy.evaluate("write_file", {"path": "/tmp/a.txt", "content": "test"}, ["read_file", "write_file"])
    if result2.decision == PolicyDecision.REQUIRE_APPROVAL:
        success.append('PolicyEngine: write_file requires approval')
    else:
        errors.append('PolicyEngine: write_file should require approval')
    
    # Test unknown tool denied
    result3 = policy.evaluate("delete_file", {"path": "/tmp/a.txt"}, ["read_file"])
    if result3.decision == PolicyDecision.DENY:
        success.append('PolicyEngine: unknown tool denied')
    else:
        errors.append('PolicyEngine: unknown tool should be denied')
except Exception as e:
    errors.append(f'PolicyEngine test failed: {e}')

# 7. Check provider factory still works
try:
    from providers.factory import create_provider
    from providers.local_llm import LocalLLMProvider
    
    # Test creating local provider
    settings = type('Settings', (), {'provider': 'llama_cpp'})()
    # Can't fully test without proper Settings, just verify import works
    success.append('Provider factory: import successful')
except Exception as e:
    errors.append(f'Provider factory test failed: {e}')

# Summary
print("=" * 60)
print("IMPLEMENTATION VERIFICATION RESULTS")
print("=" * 60)
print()
print(f"SUCCESS: {len(success)} checks")
for s in success:
    print(f"  ✓ {s}")
print()
print(f"ERRORS: {len(errors)} check{'s' if len(errors) != 1 else ''}")
for e in errors:
    print(f"  ✗ {e}")
print()
if errors:
    print("STATUS: NEEDS IMPROVEMENT - " + str(len(errors)) + " issue(s) found")
    sys.exit(1)
else:
    print("STATUS: ALL CHECKS PASSED")
    sys.exit(0)