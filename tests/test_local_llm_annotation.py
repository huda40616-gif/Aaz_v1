"""Regresi: anotasi LocalLLMProvider.complete harus dapat diintrospeksi."""

import inspect
import unittest

from providers.local_llm import LocalLLMProvider


class LocalLLMAnnotationTests(unittest.TestCase):
    def test_complete_signature_annotation_resolves(self):
        signature = inspect.signature(LocalLLMProvider.complete)

        self.assertIn("response_format", signature.parameters)
        self.assertIsNone(
            signature.parameters["response_format"].default
        )


if __name__ == "__main__":
    unittest.main()
