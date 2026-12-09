"""Regresi: anotasi AgentRuntime.ask harus dapat diintrospeksi.

`AgentRuntime.ask` memakai `Optional[...]` pada parameter `response_format`.
Jika `Optional` tidak diimpor, Python 3.14 (PEP 649) dapat mengimpor modul,
tetapi `inspect.signature()` dan `typing.get_type_hints()` gagal dengan
`NameError`. Tes ini mengunci kontrak anotasi tersebut.
"""

import inspect
import typing
import unittest

from runtime.agent_runtime import AgentRuntime


class AgentRuntimeAnnotationTests(unittest.TestCase):
    def test_ask_signature_annotation_resolves(self):
        signature = inspect.signature(AgentRuntime.ask)

        self.assertIn("response_format", signature.parameters)
        self.assertIsNone(
            signature.parameters["response_format"].default
        )

    def test_ask_type_hints_resolve(self):
        hints = typing.get_type_hints(AgentRuntime.ask)

        self.assertIn("response_format", hints)


if __name__ == "__main__":
    unittest.main()
