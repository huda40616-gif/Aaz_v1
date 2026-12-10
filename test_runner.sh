#!/bin/bash
cd /data/data/com.termux/files/home/agentic-ai-zero
python -m pytest tests/test_smart_router.py -v --tb=short
echo "---"
python -m pytest tests/test_provider_integration.py -v --tb=short
echo "---"
git status --porcelain