#!/usr/bin/env python3
import sys
sys.path.insert(0, '.')
import unittest
from tests.test_json_schema_audit import TestJSaaS

if __name__ == '__main__':
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestJSaaS)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    print(f'\nOverall: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors')
    for f in result.failures:
        print('FAILURE:', f[0])
        print(f'  {f[1][:300]}')
    for e in result.errors:
        print('ERROR:', e[0])
        print(f'  {e[1][:300]}')
    sys.exit(0 if result.wasSuccessful() else 1)