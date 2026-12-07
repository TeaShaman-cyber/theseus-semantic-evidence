import unittest

from hypothesis import given, settings
from hypothesis import strategies as st

from theseus_semantic_evidence.access import AddressSpaceSpec, merge

events = st.tuples(
    st.sampled_from(["ram", "io"]),
    st.sampled_from(["READ", "WRITE"]),
    st.integers(min_value=0, max_value=2**32 - 1),
    st.integers(min_value=1, max_value=16),
)


class AccessProperties(unittest.TestCase):
    @settings(max_examples=200, deadline=None, derandomize=True)
    @given(st.lists(events, min_size=1, max_size=30), st.lists(events, min_size=1, max_size=30))
    def test_projection_and_sequence(self, first, second):
        a = {
            "id": "a",
            "scope": "scope",
            "kind": "witness",
            "values": list(map(list, first)),
            "family": "A",
            "reason": None,
        }
        b = {**a, "id": "b", "values": list(map(list, second)), "family": "B"}
        result = merge("scope", [a, b])
        self.assertEqual(result["witnesses"], sorted(set(first + second)))
        self.assertEqual(result["source_values"], {"a": first, "b": second})
        self.assertEqual(result["input_occurrences"], {"a": len(first), "b": len(second)})
        self.assertEqual(result, merge("scope", [b, a, b]))

    @settings(max_examples=400, deadline=None, derandomize=True)
    @given(st.integers(1, 16), st.integers(1, 8), st.integers(-2, 2), st.integers(0, 20))
    def test_normalized_boundary(self, bits, unit, delta, width):
        spec = AddressSpaceSpec(bits, unit)
        raw = (1 << bits) + delta
        start = raw * unit
        capacity = (1 << bits) * unit
        expected = 0 <= raw < 1 << bits and width > 0 and start + width <= capacity
        if expected:
            self.assertEqual(spec.normalize(raw, width, (bits + 7) // 8), start)
        else:
            with self.assertRaises(ValueError):
                spec.normalize(raw, width, (bits + 7) // 8)
