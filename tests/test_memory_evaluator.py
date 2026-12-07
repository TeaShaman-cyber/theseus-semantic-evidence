"""Synthetic one-block SSA memory effect candidates."""

import hashlib
import json
import unittest

from theseus_semantic_evidence.access import AddressSpaceSpec
from theseus_semantic_evidence.memory import ByteMemory
from theseus_semantic_evidence.memory_evaluator import MemoryBudget, evaluate_memory


def const(value, size=2):
    return {"space": "const", "offset": format(value, "x"), "size": size}


def param(n, size=2):
    return {"space": "register", "offset": format(n * 2, "x"), "size": size, "param": n}


def op(oid, code, inputs, output=None):
    return {"id": oid, "code": code, "dead": False, "inputs": inputs, "output": output}


def capture(ops):
    identity = {
        "capture": "synthetic",
        "target_sha256": "a" * 64,
        "language": "CP1600",
        "compiler": "default",
        "procedure": "fixture",
    }
    raw = json.dumps(
        {
            **identity,
            "schema": "theseus.high-cfg-ssa.v0",
            "coverage": "block-members",
            "blocks": [{"id": 0, "edges": [], "ops": ops}],
        }
    ).encode()
    return raw, {"identity": identity, "sha256": hashlib.sha256(raw).hexdigest()}


SID = const(1, 4)
OUT = {"space": "unique", "offset": "10", "size": 2, "def": "read"}
STORE = op("write", "STORE", [SID, param(0), param(1)])
LOAD = op("read", "LOAD", [SID, param(0)], OUT)
RET = op("return", "RETURN", [const(0), OUT])
OPS = [STORE, LOAD, RET]


class MemoryEvaluatorTests(unittest.TestCase):
    def run_ops(self, ops=OPS, seeds=None, budget=None, spaces=None, memory=None):
        initial = ByteMemory("fixture", "big", {"ram": AddressSpaceSpec(16, 2)}, {})
        return evaluate_memory(
            *capture(ops),
            {0: 0x1234, 1: 0xABCD} if seeds is None else seeds,
            initial if memory is None else memory,
            spaces={1: "ram"} if spaces is None else spaces,
            budget=MemoryBudget() if budget is None else budget,
        )

    def test_normalized_store_load(self):
        r = self.run_ops()
        self.assertEqual((r.status, r.return_value), ("RETURN", 0xABCD))
        self.assertEqual(r.events, (("ram", "WRITE", 0x2468, 2), ("ram", "READ", 0x2468, 2)))
        self.assertEqual(r.memory.read("ram", 0x2468, 2), (0xAB, 0xCD))
        self.assertEqual(r.dispatched, 3)

    def test_unknown_value_erases_and_unknown_pointer_stops(self):
        initial = ByteMemory("fixture", "big", {"ram": AddressSpaceSpec(16, 2)}, {}).write_int(
            "ram", 0x2468, 2, 55
        )
        r = self.run_ops(seeds={0: 0x1234}, memory=initial)
        self.assertEqual((r.status, r.return_value), ("UNKNOWN_RETURN", None))
        self.assertEqual(r.memory.read("ram", 0x2468, 2), (None, None))
        self.assertEqual(initial.read_int("ram", 0x2468, 2), 55)
        r = self.run_ops(seeds={1: 5}, memory=initial)
        self.assertEqual((r.status, r.events, r.memory), ("UNKNOWN_ADDRESS", (), initial))

    def test_bounds_and_budget_preserve_prefix(self):
        r = self.run_ops(seeds={0: 0xFFFF, 1: 0x1234})
        self.assertEqual(r.status, "RETURN")
        self.assertEqual(r.events[0], ("ram", "WRITE", 0x1FFFE, 2))
        wide = op("wide", "STORE", [SID, param(0), const(0x12345678, 4)])
        r = self.run_ops([wide, LOAD, RET], seeds={0: 0xFFFF})
        self.assertEqual((r.status, r.events), ("ADDRESS_RANGE", ()))
        r = self.run_ops(budget=MemoryBudget(operations=1))
        self.assertEqual(
            (r.status, r.dispatched, r.events), ("OP_LIMIT", 1, (("ram", "WRITE", 0x2468, 2),))
        )
        self.assertEqual(r.memory.read_int("ram", 0x2468, 2), 0xABCD)
        r = self.run_ops(budget=MemoryBudget(cells=1))
        self.assertEqual((r.status, r.events, dict(r.memory.known)), ("CELL_LIMIT", (), {}))

    def test_unsupported_direct_ram_and_pointer_size(self):
        direct = op("read", "COPY", [{"space": "ram", "offset": "2468", "size": 2}], OUT)
        r = self.run_ops([STORE, direct, RET])
        self.assertEqual(
            (r.status, r.events), ("UNSUPPORTED_VARNODE", (("ram", "WRITE", 0x2468, 2),))
        )
        r = self.run_ops([op("write", "STORE", [SID, param(0, 4), param(1)]), LOAD, RET])
        self.assertEqual((r.status, r.events), ("POINTER_WIDTH", ()))
        self.assertEqual(self.run_ops(spaces={}).status, "UNKNOWN_SPACE")

    def test_scope_and_admission(self):
        self.assertNotEqual(
            self.run_ops().scope, self.run_ops(budget=MemoryBudget(operations=4)).scope
        )
        with self.assertRaisesRegex(ValueError, "^capture limit$"):
            self.run_ops(budget=MemoryBudget(capture_bytes=1))
        with self.assertRaisesRegex(ValueError, "^budget$"):
            MemoryBudget(operations=-1)
        initial = ByteMemory("fixture", "big", {"ram": AddressSpaceSpec(16, 2)}, {("ram", 0): 1})
        with self.assertRaisesRegex(ValueError, "^initial cell limit$"):
            self.run_ops(memory=initial, budget=MemoryBudget(cells=0))

    def test_partial_overlap_and_order(self):
        word = op("wide", "STORE", [SID, param(0), const(0x11223344, 4)])
        part = op("part", "STORE", [SID, const(0x1235), const(0x7788)])
        out = {**OUT, "size": 4}
        read = op("read", "LOAD", [SID, param(0)], out)
        ret = op("return", "RETURN", [const(0), out])
        r = self.run_ops([word, part, read, ret], budget=MemoryBudget(cells=4))
        self.assertEqual((r.status, r.return_value), ("RETURN", 0x11227788))
        self.assertEqual(
            r.events,
            (("ram", "WRITE", 0x2468, 4), ("ram", "WRITE", 0x246A, 2), ("ram", "READ", 0x2468, 4)),
        )
        r = self.run_ops([part, word, read, ret], budget=MemoryBudget(cells=4))
        self.assertEqual(r.return_value, 0x11223344)

    def test_copy_and_budget_before_return(self):
        copy = op("read", "COPY", [const(0x1234)], OUT)
        r = self.run_ops([copy, RET], budget=MemoryBudget(operations=2))
        self.assertEqual(
            (r.status, r.return_value, r.dispatched, r.return_reached), ("RETURN", 0x1234, 2, True)
        )
        r = self.run_ops([copy, RET], budget=MemoryBudget(operations=1))
        self.assertEqual((r.status, r.dispatched, r.return_reached), ("OP_LIMIT", 1, False))
        r = self.run_ops(budget=MemoryBudget(operations=0))
        self.assertEqual((r.status, r.dispatched, r.events), ("OP_LIMIT", 0, ()))
        r = self.run_ops([copy])
        self.assertEqual((r.status, r.dispatched), ("MISSING_RETURN", 1))

    def test_stop_reasons_and_return_reachability(self):
        for changed, expected in (
            ({**STORE, "dead": True}, "UNSUPPORTED_DEAD"),
            ({**STORE, "code": "TRAP"}, "UNSUPPORTED_OP"),
            ({**STORE, "inputs": STORE["inputs"][:2]}, "UNSUPPORTED_SHAPE"),
            ({**STORE, "inputs": [const(1), param(0), param(1)]}, "UNSUPPORTED_SHAPE"),
            ({**STORE, "inputs": [param(2, 4), param(0), param(1)]}, "UNSUPPORTED_SHAPE"),
        ):
            with self.subTest(expected=expected):
                r = self.run_ops([changed, LOAD, RET])
                self.assertEqual((r.status, r.dispatched, r.events), (expected, 1, ()))
        r = self.run_ops([STORE, LOAD, {**RET, "inputs": [const(0)]}])
        self.assertEqual((r.status, r.return_reached, r.dispatched), ("UNSUPPORTED_SHAPE", True, 3))
        self.assertEqual(len(r.events), 2)
        r = self.run_ops([STORE, LOAD, {**RET, "dead": True}])
        self.assertEqual((r.status, r.return_reached), ("UNSUPPORTED_DEAD", True))

    def test_definition_and_scope_rejection(self):
        before = op("first", "STORE", [SID, param(0), OUT])
        r = self.run_ops([before, LOAD, RET])
        self.assertEqual((r.status, r.events, r.dispatched), ("UNSUPPORTED_DEFINITION", (), 1))
        r = self.run_ops([STORE, LOAD, {**RET, "inputs": [const(0), {**OUT, "param": 0}]}])
        self.assertEqual((r.status, r.return_reached), ("UNSUPPORTED_DEFINITION", True))
        for seeds in ({-1: 0}, {0: -1}, {True: 1}, {0: True}, {0: 2**64}):
            with self.assertRaisesRegex(ValueError, "^seed$"):
                self.run_ops(seeds=seeds)
        with self.assertRaisesRegex(ValueError, "^space mapping$"):
            self.run_ops(spaces={True: "ram"})
        with self.assertRaisesRegex(ValueError, "^assumption limit$"):
            self.run_ops(budget=MemoryBudget(assumptions=1))
        with self.assertRaisesRegex(ValueError, "^memory space$"):
            self.run_ops(
                memory=ByteMemory("fixture", "big", {"register": AddressSpaceSpec(16, 2)}, {})
            )

    def test_scope_snapshot_and_byte_order(self):
        seeds = {0: 0x1234, 1: 0xABCD}
        mapping = {1: "ram"}
        initial = ByteMemory("fixture", "little", {"ram": AddressSpaceSpec(16, 2)}, {})
        r = self.run_ops(seeds=seeds, spaces=mapping, memory=initial)
        seeds.clear()
        mapping.clear()
        self.assertEqual(r.scope.seeds, ((0, 0x1234), (1, 0xABCD)))
        self.assertEqual(r.scope.spaces, ((1, "ram"),))
        self.assertEqual(r.scope.initial, initial)
        raw, record = capture(OPS)
        self.assertEqual(r.scope.packet_sha256, hashlib.sha256(raw).hexdigest())
        self.assertEqual(r.scope.identity, tuple(sorted(record["identity"].items())))
        self.assertEqual(r.memory.read("ram", 0x2468, 2), (0xCD, 0xAB))
        self.assertEqual(r.return_value, 0xABCD)
        self.assertEqual(dict(initial.known), {})

    def test_reject_multiblock_capture(self):
        raw, rec = capture(OPS)
        p = json.loads(raw)
        p["blocks"].append({"id": 1, "ops": [], "edges": []})
        raw = json.dumps(p).encode()
        rec["sha256"] = hashlib.sha256(raw).hexdigest()
        initial = ByteMemory("fixture", "big", {"ram": AddressSpaceSpec(16, 2)}, {})
        r = evaluate_memory(raw, rec, {}, initial, spaces={1: "ram"}, budget=MemoryBudget())
        self.assertEqual((r.status, r.dispatched, r.events), ("UNSUPPORTED_CFG", 0, ()))

    def test_exact_admission_limits_and_unknown_write(self):
        raw, _ = capture(OPS)
        r = self.run_ops(budget=MemoryBudget(capture_bytes=len(raw), assumptions=4, cells=2))
        self.assertEqual(r.status, "RETURN")
        with self.assertRaisesRegex(ValueError, "^assumption limit$"):
            self.run_ops(budget=MemoryBudget(assumptions=3))
        r = self.run_ops(seeds={0: 0x1234}, budget=MemoryBudget(cells=0))
        self.assertEqual(
            (r.status, r.dispatched, r.events),
            ("UNKNOWN_RETURN", 3, (("ram", "WRITE", 0x2468, 2), ("ram", "READ", 0x2468, 2))),
        )
        initial = ByteMemory("fixture", "big", {"ram": AddressSpaceSpec(16, 2)}, {("ram", 0): 1})
        r = self.run_ops(seeds={0: 0x1234}, memory=initial, budget=MemoryBudget(cells=1))
        self.assertEqual(r.memory, initial)
        self.assertEqual(r.status, "UNKNOWN_RETURN")

    def test_assumption_integer_boundaries(self):
        r = self.run_ops(
            seeds={0: 0, 1: 0, 2**64 - 1: 2**64 - 1}, spaces={1: "ram", 0: "ram", 2**64 - 1: "ram"}
        )
        self.assertEqual((r.status, r.return_value), ("RETURN", 0))
        for seeds in ({2**64: 0},):
            with self.assertRaisesRegex(ValueError, "^seed$"):
                self.run_ops(seeds=seeds)
        for mapping in ({-1: "ram"}, {2**64: "ram"}, {1: 2}):
            with self.assertRaisesRegex(ValueError, "^space mapping$"):
                self.run_ops(spaces=mapping)
        self.assertEqual(self.run_ops(spaces={1: "missing"}).status, "UNKNOWN_SPACE")

    def test_pointer_and_space_id_boundary(self):
        initial = ByteMemory("fixture", "big", {"ram": AddressSpaceSpec(9, 2)}, {})
        r = self.run_ops(seeds={0: 511, 1: 1}, memory=initial)
        self.assertEqual((r.status, r.return_value), ("RETURN", 1))
        r = self.run_ops([op("write", "STORE", [const(2**32, 4), param(0), param(1)]), LOAD, RET])
        self.assertEqual((r.status, r.events), ("UNKNOWN_SPACE", ()))

    def test_output_shapes(self):
        for output in ({**OUT, "space": "ram"}, {**OUT, "space": "const"}):
            r = self.run_ops([op("read", "COPY", [const(1)], output)])
            self.assertEqual((r.status, r.dispatched, r.events), ("UNSUPPORTED_VARNODE", 1, ()))
        output = {**OUT, "space": "register"}
        r = self.run_ops(
            [op("read", "COPY", [const(1)], output), {**RET, "inputs": [const(0), output]}]
        )
        self.assertEqual((r.status, r.return_value), ("RETURN", 1))
        for bad in (
            op("read", "COPY", [], OUT),
            op("read", "COPY", [const(1)]),
            op("read", "COPY", [const(1, 1)], OUT),
        ):
            r = self.run_ops([bad])
            self.assertEqual(
                (r.status, r.dispatched, r.return_reached), ("UNSUPPORTED_SHAPE", 1, False)
            )

    def test_validate_the_actual_assumption_snapshot(self):
        from collections.abc import Mapping

        class ChangingMapping(Mapping):
            """Deterministic stand-in for a mapping changed between observations."""

            def __init__(self, before, extra):
                self.data = dict(before)
                self.extra = extra

            def __len__(self):
                return len(self.data)

            def items(self):
                return tuple(self.data.items())

            def __iter__(self):
                self.data.update(self.extra)
                return iter(self.data)

            def __getitem__(self, key):
                return self.data[key]

        seeds = ChangingMapping({0: 0x1234, 1: 0xABCD}, {2: 0})
        with self.assertRaisesRegex(ValueError, "^assumption limit$"):
            self.run_ops(seeds=seeds, budget=MemoryBudget(assumptions=4))
        spaces = ChangingMapping({1: "ram"}, {-1: "ram"})
        with self.assertRaisesRegex(ValueError, "^space mapping$"):
            self.run_ops(spaces=spaces)

    def test_oversized_assumptions_rejected_before_copy(self):
        from collections.abc import Mapping

        class Oversized(Mapping):
            def __len__(self):
                return 4096

            def __iter__(self):
                raise AssertionError("oversized assumptions must not be copied")

            def __getitem__(self, key):
                raise KeyError(key)

        with self.assertRaisesRegex(ValueError, "^assumption limit$"):
            self.run_ops(seeds=Oversized())
        with self.assertRaisesRegex(ValueError, "^assumption limit$"):
            self.run_ops(spaces=Oversized())
