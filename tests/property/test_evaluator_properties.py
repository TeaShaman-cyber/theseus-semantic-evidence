"""Property replay over the owned swap_mov capture."""

import json
import unittest
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from theseus_semantic_evidence.evaluator import evaluate

FIXTURES = Path(__file__).parents[1] / "fixtures/cfg"
NAME = "swap_mov.bin.packet.json"
RAW = (FIXTURES / NAME).read_bytes()
RECORD = json.loads((FIXTURES / "manifest.json").read_text())["packets"][NAME]


class EvaluatorProperties(unittest.TestCase):
    @settings(max_examples=200, deadline=None, derandomize=True)
    @given(
        st.integers(min_value=0, max_value=2**32 - 1),
        st.integers(min_value=0, max_value=2**32 - 1),
        st.integers(min_value=0, max_value=12),
    )
    def test_swap_parity_and_trace(self, a, b, n):
        result = evaluate(RAW, RECORD, {0: a, 1: b, 2: n}, {}, spaces={})
        self.assertEqual(result.status, "RETURN")
        self.assertEqual(result.return_value, ((b + 2 * a) if n % 2 else (a + 2 * b)) % 2**32)
        self.assertEqual(result.history, [0] + [1, 2] * n + [1, 3])
        self.assertEqual(result.reads, [])
