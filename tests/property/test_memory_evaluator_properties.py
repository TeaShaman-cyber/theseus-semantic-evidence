"""Finite exact-target replay controls; not machine execution."""

import hashlib
import json
import unittest

from hypothesis import given, settings
from hypothesis import strategies as st

from theseus_semantic_evidence.access import AddressSpaceSpec
from theseus_semantic_evidence.memory import ByteMemory
from theseus_semantic_evidence.memory_evaluator import MemoryBudget, evaluate_memory


class MemoryEvaluatorProperties(unittest.TestCase):
    @settings(max_examples=300, deadline=None, derandomize=True)
    @given(
        st.integers(1, 8),
        st.integers(1, 4),
        st.integers(1, 8),
        st.integers(0, 256),
        st.sampled_from(("little", "big")),
        st.integers(0, 8),
        st.integers(0, 2**64 - 1),
    )
    def test_write_and_read_against_byte_oracle(self, bits, unit, width, raw, endian, cells, value):
        value %= 1 << (width * 8)
        initial = ByteMemory("fixture", endian, {"ram": AddressSpaceSpec(bits, unit)}, {})
        sid = {"space": "const", "offset": "1", "size": 4}
        pointer = {"space": "register", "offset": "0", "size": 1, "param": 0}
        data = {"space": "register", "offset": "2", "size": width, "param": 1}
        out = {"space": "unique", "offset": "4", "size": width, "def": "read"}
        ops = [
            {"id": "write", "code": "STORE", "dead": False, "inputs": [sid, pointer, data]},
            {"id": "read", "code": "LOAD", "dead": False, "inputs": [sid, pointer], "output": out},
            {
                "id": "return",
                "code": "RETURN",
                "dead": False,
                "inputs": [{"space": "const", "offset": "0", "size": 1}, out],
            },
        ]
        ident = {
            "capture": "property",
            "target_sha256": "a" * 64,
            "language": "synthetic",
            "compiler": "default",
            "procedure": "fixture",
        }
        packet = json.dumps(
            {
                **ident,
                "schema": "theseus.high-cfg-ssa.v0",
                "coverage": "block-members",
                "blocks": [{"id": 0, "edges": [], "ops": ops}],
            }
        ).encode()
        record = {"identity": ident, "sha256": hashlib.sha256(packet).hexdigest()}
        r = evaluate_memory(
            packet,
            record,
            {0: raw, 1: value},
            initial,
            spaces={1: "ram"},
            budget=MemoryBudget(cells=cells),
        )
        offset = raw * unit
        if raw > 255:
            expected = "UNKNOWN_ADDRESS"
        elif raw >= (1 << bits) or offset + width > (1 << bits) * unit:
            expected = "ADDRESS_RANGE"
        elif cells < width:
            expected = "CELL_LIMIT"
        else:
            expected = "RETURN"
        self.assertEqual(r.status, expected)
        if expected == "RETURN":
            self.assertEqual(r.return_value, value)
            self.assertEqual(
                r.memory.read("ram", offset, width), tuple(value.to_bytes(width, endian))
            )
            self.assertEqual(
                r.events, (("ram", "WRITE", offset, width), ("ram", "READ", offset, width))
            )
        else:
            self.assertEqual((r.events, r.memory, r.return_reached), ((), initial, False))
        self.assertEqual(dict(initial.known), {})

    @settings(max_examples=300, deadline=None, derandomize=True)
    @given(st.integers(1, 8), st.integers(0, 2**64 - 1), st.integers(0, 2**64 - 1))
    def test_scalars_against_unsigned_oracle(self, width, left, right):
        mask = (1 << (8 * width)) - 1
        left, right = left & mask, right & mask
        initial = ByteMemory("scalar fixture", "little", {"ram": AddressSpaceSpec(64, 1)}, {})
        ident = {
            "capture": "scalar-property",
            "target_sha256": "a" * 64,
            "language": "synthetic",
            "compiler": "default",
            "procedure": "fixture",
        }
        a = {"space": "register", "offset": "0", "size": width, "param": 0}
        b = {"space": "register", "offset": "8", "size": width, "param": 1}
        for code, size, expected in (
            ("INT_ADD", width, (left + right) & mask),
            ("INT_MULT", width, (left * right) & mask),
            ("INT_EQUAL", 1, int(left == right)),
            ("INT_NOTEQUAL", 1, int(left != right)),
            ("INT_LESS", 1, int(left < right)),
        ):
            out = {"space": "unique", "offset": "10", "size": size, "def": "calc"}
            ops = [
                {"id": "calc", "code": code, "dead": False, "inputs": [a, b], "output": out},
                {
                    "id": "ret",
                    "code": "RETURN",
                    "dead": False,
                    "inputs": [{"space": "const", "offset": "0", "size": 1}, out],
                },
            ]
            raw = json.dumps(
                {
                    **ident,
                    "schema": "theseus.high-cfg-ssa.v0",
                    "coverage": "block-members",
                    "blocks": [{"id": 0, "edges": [], "ops": ops}],
                }
            ).encode()
            record = {"identity": ident, "sha256": hashlib.sha256(raw).hexdigest()}
            for cfg in (False, True):
                result = evaluate_memory(
                    raw,
                    record,
                    {0: left, 1: right},
                    initial,
                    spaces={1: "ram"},
                    budget=MemoryBudget(),
                    follow_cfg=cfg,
                )
                self.assertEqual((result.status, result.return_value), ("RETURN", expected))
                self.assertEqual(
                    (result.events, result.memory, result.dispatched), ((), initial, 2)
                )
