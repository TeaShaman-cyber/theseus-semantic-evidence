"""Cross-check sparse byte memory with an independent finite concrete oracle."""

import unittest
from itertools import product

from hypothesis import given, settings
from hypothesis import strategies as st

from theseus_semantic_evidence.access import AddressSpaceSpec
from theseus_semantic_evidence.memory import ByteMemory

CELL = st.sampled_from((None, 0, 1))


def completions(state):
    return product(*((0, 1) if value is None else (value,) for value in state))


class MemoryProperties(unittest.TestCase):
    @settings(max_examples=400, deadline=None, derandomize=True)
    @given(st.lists(CELL, min_size=4, max_size=4), st.data())
    def test_may_write_matches_concrete_oracle(self, state, data):
        payload = tuple(data.draw(st.lists(CELL, min_size=1, max_size=4)))
        starts = sorted(data.draw(st.sets(st.integers(0, 4 - len(payload)), min_size=1)))
        memory = ByteMemory("fixture", "little", {"ram": AddressSpaceSpec(2, 1)}, {})
        memory = memory.write("ram", 0, tuple(state))
        result = memory.may_write(tuple(("ram", start) for start in starts), payload)
        possible = [set() for _ in state]
        for before in completions(state):
            for start in starts:
                for values in completions(payload):
                    concrete = before[:start] + values + before[start + len(values) :]
                    for i, value in enumerate(concrete):
                        possible[i].add(value)
        expected = tuple(next(iter(s)) if len(s) == 1 else None for s in possible)
        self.assertEqual(result.read("ram", 0, 4), expected)
        self.assertEqual(memory.read("ram", 0, 4), tuple(state))

    @settings(max_examples=200, deadline=None, derandomize=True)
    @given(st.sampled_from(("little", "big")), st.binary(min_size=1, max_size=8))
    def test_integer_roundtrip(self, endian, raw):
        m = ByteMemory("fixture", endian, {"ram": AddressSpaceSpec(3, 1)}, {})
        value = int.from_bytes(raw, endian)
        self.assertEqual(
            m.write_int("ram", 0, len(raw), value).read("ram", 0, len(raw)), tuple(raw)
        )
        self.assertEqual(m.write("ram", 0, tuple(raw)).read_int("ram", 0, len(raw)), value)
