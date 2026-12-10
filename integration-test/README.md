# Integration Test Documentation

## Purpose

The `integration-test/` directory contains integration tests for Agentic AI Zero. These tests verify that the individual components of the system work together correctly end-to-end, covering interactions between the agent executor, planner, verifier, orchestrator, and the FreeLLMAPI backend.

Integration tests complement unit tests by exercising real workflows, tool invocations, and inter-module communication rather than isolated functions.

## Expected Files

The following files are expected to reside in this directory:

| File | Description |
|------|-------------|
| `README.md` | This documentation file. |
| `test_*.py` | Integration test modules covering specific workflows. |
| `conftest.py` | Shared pytest fixtures and configuration for integration tests. |
| `pytest.ini` | Pytest configuration specific to integration tests. |
| `fixtures/` | Test data, mock responses, and sample inputs used by integration tests. |

> Note: Only `README.md` is created at this time. The remaining files are expected to be added as the integration test suite grows.

## Running Integration Tests

1. Ensure the Agentic AI Zero environment is activated and all dependencies are installed.
2. Configure the FreeLLMAPI backend endpoint and credentials via environment variables (e.g., `FREELLMAPI_BASE_URL`, `FREELLMAPI_API_KEY`).
3. From the project root, run:

   ```bash
   pytest integration-test/ -v
   ```

4. To run a specific test module:

   ```bash
   pytest integration-test/test_<name>.py -v
   ```

5. Integration tests may require network access to the FreeLLMAPI backend. Ensure connectivity before running.

## Important Notes for Developers

- **Do not commit secrets.** API keys and tokens must be provided via environment variables, never hardcoded in test files.
- **Tests must be deterministic.** Avoid reliance on external state that cannot be reset between runs.
- **Clean up resources.** Any files, sessions, or backend state created during a test must be cleaned up in teardown fixtures.
- **Keep tests isolated.** Each integration test should be runnable independently without depending on the side effects of another test.
- **Environment compatibility.** This project targets Android + Termux (ARM64). Tests should avoid platform-specific assumptions where possible.
- **Approval gating.** Integration tests that trigger real agent actions must respect the approval gates defined by the Executor role. Do not bypass user consent in test scenarios.
- **Report failures honestly.** If a test fails, do not mask the failure. Capture and report the actual error output and evidence.