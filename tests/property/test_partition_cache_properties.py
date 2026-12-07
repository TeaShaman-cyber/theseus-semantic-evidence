"""Differential checks of the opt-in replay cache against exact enumeration."""

import hashlib
import json
import unittest

from hypothesis import given, settings
from hypothesis import strategies as st

from theseus_semantic_evidence.access import AddressSpaceSpec
from theseus_semantic_evidence.memory import ByteMemory
from theseus_semantic_evidence.memory_evaluator import MemoryBudget
from theseus_semantic_evidence.memory_partition import PartitionBudget, evaluate_partition


def const(v, width=1):
    return {"space": "const", "offset": format(v, "x"), "size": width}


def param(n, width=1):
    return {"space": "register", "offset": format(n, "x"), "size": width, "param": n}


def op(oid, code, inputs, output=None, **extra):
    return {"id": oid, "code": code, "dead": False, "inputs": inputs, "output": output, **extra}


def branch(bid, yes, no):
    return {
        "id": bid,
        "ops": [op(f"g{bid}", "CBRANCH", [const(0), param(0)], true=yes, false=no)],
        "edges": [{"out": 0, "dst": no, "in": 0}, {"out": 1, "dst": yes, "in": 0}],
    }


def leaf(bid, payload):
    pointer = const(bid)
    out = {"space": "unique", "offset": format(bid, "x"), "size": 2, "def": f"load{bid}"}
    return {
        "id": bid,
        "edges": [],
        "ops": [
            op(f"store{bid}", "STORE", [const(1, 4), pointer, payload]),
            op(f"load{bid}", "LOAD", [const(1, 4), pointer], out),
            op(f"ret{bid}", "RETURN", [const(0), out]),
        ],
    }


class PartitionCacheProperties(unittest.TestCase):
    @settings(max_examples=300, deadline=None, derandomize=True)
    @given(
        st.lists(st.integers(0, 300), min_size=1, max_size=8, unique=True),
        st.lists(st.integers(0, 65536), min_size=1, max_size=4, unique=True),
        st.booleans(),
        st.sampled_from(("little", "big")),
        st.integers(0, 20),
        st.integers(0, 80),
        st.integers(0, 60),
        st.integers(0, 8),
        st.integers(0, 5),
        st.integers(0, 3),
    )
    def test_repeated_guards_memory_and_limits(
        self,
        flags,
        payloads,
        exact_guard,
        endian,
        cases,
        operations,
        blocks,
        local_ops,
        local_blocks,
        cells,
    ):
        # The second branch reuses the first seed; it cannot flip independently.
        payload = param(0 if exact_guard else 1, 2)
        ident = {
            "capture": "property",
            "target_sha256": "a" * 64,
            "language": "synthetic",
            "compiler": "default",
            "procedure": "cache",
        }
        raw = json.dumps(
            {
                **ident,
                "schema": "theseus.high-cfg-ssa.v0",
                "coverage": "block-members",
                "blocks": [
                    branch(0, 1, 2),
                    branch(1, 3, 4),
                    leaf(2, payload),
                    leaf(3, payload),
                    leaf(4, payload),
                ],
            }
        ).encode()
        record = {"identity": ident, "sha256": hashlib.sha256(raw).hexdigest()}
        initial = ByteMemory("fixture", endian, {"ram": AddressSpaceSpec(8, 2)}, {})
        args = (raw, record, {}, initial)
        kw = {
            "spaces": {1: "ram"},
            "domains": ((0, tuple(flags)), (1, tuple(payloads)), (9, (0, 1))),
            "budget": PartitionBudget(cases=cases, operations=operations, blocks=blocks),
            "replay_budget": MemoryBudget(operations=local_ops, blocks=local_blocks, cells=cells),
        }
        baseline = evaluate_partition(*args, **kw)
        cached = evaluate_partition(*args, **kw, cache_replays=True)
        auto = evaluate_partition(*args, **kw, cache_replays="auto")
        for cap in (0, 3, 32):
            prefix = evaluate_partition(*args, **kw, cache_replays="prefix", prefix_nodes=cap)
            self.assertEqual(prefix, baseline)
            self.assertEqual(prefix.common_return, baseline.common_return)
        self.assertEqual(auto, baseline)
        self.assertEqual(auto.common_return, baseline.common_return)
        self.assertEqual(cached, baseline)
        self.assertEqual(cached.common_return, baseline.common_return)
        self.assertEqual(dict(initial.known), {})
