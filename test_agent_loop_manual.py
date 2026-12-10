#!/usr/bin/env python3
import sys
sys.path.insert(0, '.')
import unittest
from tests.test_agent_loop import AgentLoopTests

if __name__ == '__main__':
    suite = unittest.TestLoader().loadTestsFromTestCase(AgentLoopTests)
    runner = unittest.TextTestRunner(verbosity=1)
    result = runner.run(suite)
    print(f'\nTests: {result.testsRun}')
    print(f'Failures: {len(result.failures)}')
    print(f'Errors: {len(result.errors)}')
    sys.exit(0 if result.wasSuccessful() else 1)