with open('agents/agent_loop.py', 'r') as f:
    content = f.read()
print("File size:", len(content), "bytes")
print("Has _build_decision_schema:", "_build_decision_schema" in content)
print("Has _PYTYPE_TO_JSONSCHEMA:", "_PYTYPE_TO_JSONSCHEMA" in content)
print("Has _python_type_to_json_schema:", "_python_type_to_json_schema" in content)
print("Has oneOf:", "oneOf" in content)
print("Has enum:", "enum" in content)
print("Has additionalProperties:", "additionalProperties" in content)
EOF
python3 check.py