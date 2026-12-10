#!/usr/bin/env python3
import sys
sys.path.insert(0, '.')

import unittest
from tests.test_local_llm import LocalEndpointTests

if __name__ == '__main__':
    suite = unittest.TestLoader().loadTestsFromTestCase(LocalEndpointTests)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    print(f'\nTests run: {result.testsRun}')
    print(f'Failures: {len(result.failures)}')
    print(f'Errors: {len(result.errors)}')
    sys.exit(0 if result.wasSuccessful() else 1)