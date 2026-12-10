"""Run smart router tests."""
import sys
sys.path.insert(0, '/data/data/com.termux/files/home/agentic-ai-zero')

import pytest
if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))