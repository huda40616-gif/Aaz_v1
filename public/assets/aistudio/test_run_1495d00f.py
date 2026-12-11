#!/usr/bin/env python3
import sys
sys.path.insert(0, '.')
import unittest
from tests.test_local_llm import LocalEndpointTests, LocalRequestTests, LocalCredentialConfigTests

runner = unittest.TextTestRunner(verbosity=2)

print("=" * 70)
print("Running LocalEndpointTests")
print("=" * 70)
suite = unittest.TestLoader().loadTestsFromTestCase(LocalEndpointTests)
result = runner.run(suite)
print(f'LocalEndpointTests: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors')

print("\n" + "=" * 70)
print("Running LocalRequestTests")
print("=" * 70)
suite2 = unittest.TestLoader().loadTestsFromTestCase(LocalRequestTests)
result2 = runner.run(suite2)
print(f'LocalRequestTests: {result2.testsRun} tests, {len(result2.failures)} failures, {len(result2.errors)} errors')

print("\n" + "=" * 70)
print("Running LocalCredentialConfigTests")
print("=" * 70)
suite3 = unittest.TestLoader().loadTestsFromTestCase(LocalCredentialConfigTests)
result3 = runner.run(suite3)
print(f'LocalCredentialConfigTests: {result3.testsRun} tests, {len(result3.failures)} failures, {len(result3.errors)} errors')

print("\n" + "=" * 70)
print("SUMMARY")
print("=" * 70)
all_pass = result.wasSuccessful() and result2.wasSuccessful() and result3.wasSuccessful()
print(f'All tests passed: {all_pass}')
sys.exit(0 if all_pass else 1)