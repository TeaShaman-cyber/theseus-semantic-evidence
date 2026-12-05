import unittest

from hypothesis import given, settings
from hypothesis import strategies as st

from theseus_semantic_evidence.fusion import combine


def evidence(identity, kind, values):
    return {
        "id": identity,
        "scope": "scope",
        "kind": kind,
        "values": sorted(values),
        "family": "fixture",
        "reason": None,
    }


class FusionProperties(unittest.TestCase):
    @settings(max_examples=200, deadline=None, derandomize=True)
    @given(
        st.sets(st.integers(min_value=0, max_value=2**32 - 1)),
        st.sets(st.integers(min_value=0, max_value=2**32 - 1)),
        st.sets(st.integers(min_value=0, max_value=2**32 - 1)),
    )
    def test_bounds_and_witnesses(self, actual, extra_a, extra_b):
        rows = [evidence("a", "bound", actual | extra_a), evidence("b", "bound", actual | extra_b)]
        if actual:
            rows.append(evidence("w", "witness", actual))
        result = combine("scope", rows)
        self.assertEqual(set(result["bound"]), (actual | extra_a) & (actual | extra_b))
        self.assertNotEqual(result["status"], "CONFLICT")
        self.assertEqual(result, combine("scope", list(reversed(rows)) + rows))

    @settings(max_examples=200, deadline=None, derandomize=True)
    @given(
        st.integers(min_value=0, max_value=2**64 - 1), st.integers(min_value=0, max_value=2**64 - 1)
    )
    def test_no_candidate_promotion(self, a, b):
        result = combine(
            "scope", [evidence("a", "candidate", {a}), evidence("b", "candidate", {b})]
        )
        self.assertEqual(result["status"], "CANDIDATE")
        self.assertEqual(result["candidates"], sorted({a, b}))
        self.assertIsNone(result["bound"])
        self.assertEqual(result["witnesses"], [])
