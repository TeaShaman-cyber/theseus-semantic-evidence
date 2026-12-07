"""Synthetic exact-path CFG memory replay; no target execution."""

import hashlib
import json
import unittest

from theseus_semantic_evidence.access import AddressSpaceSpec
from theseus_semantic_evidence.memory import ByteMemory
from theseus_semantic_evidence.memory_evaluator import MemoryBudget, evaluate_memory


def const(value, size=1):
    return {"space": "const", "offset": format(value, "x"), "size": size}


def param(n, size=1):
    return {"space": "register", "offset": format(n, "x"), "size": size, "param": n}


def var(oid, offset, size=1):
    return {"space": "unique", "offset": format(offset, "x"), "size": size, "def": oid}


def op(oid, code, inputs, output=None, **extra):
    return {"id": oid, "code": code, "dead": False, "inputs": inputs, "output": output, **extra}


def edge(out, dst, slot):
    return {"out": out, "dst": dst, "in": slot}


def pred(src, out, slot):
    return {"pred": src, "out": out, "in": slot}


def block(bid, ops, edges=()):
    return {"id": bid, "ops": ops, "edges": list(edges)}


def guard(oid, value, yes, no):
    # Direct control target metadata is not a RAM data read.
    return op(
        oid, "CBRANCH", [{"space": "ram", "offset": "100", "size": 1}, value], true=yes, false=no
    )


def phi(oid, output, inputs, preds):
    return op(oid, "MULTIEQUAL", inputs, output, preds=preds)


def capture(blocks):
    identity = {
        "capture": "synthetic-path",
        "target_sha256": "a" * 64,
        "language": "synthetic",
        "compiler": "default",
        "procedure": "fixture",
    }
    raw = json.dumps(
        {
            **identity,
            "schema": "theseus.high-cfg-ssa.v0",
            "coverage": "block-members",
            "blocks": blocks,
        }
    ).encode()
    return raw, {"identity": identity, "sha256": hashlib.sha256(raw).hexdigest()}


SID = const(1, 4)
RAM = AddressSpaceSpec(8, 2)


def diamond():
    pointer = var("p", 8)
    read = var("read", 9, 2)
    return [
        block(0, [guard("branch", param(0), 1, 2)], [edge(0, 2, 0), edge(1, 1, 0)]),
        block(1, [op("left", "STORE", [SID, const(3), const(0x1234, 2)])], [edge(0, 3, 1)]),
        block(2, [op("right", "STORE", [SID, const(4), const(0x5678, 2)])], [edge(0, 3, 0)]),
        block(
            3,
            [
                phi("p", pointer, [const(4), const(3)], [pred(2, 0, 0), pred(1, 0, 1)]),
                op("read", "LOAD", [SID, pointer], read),
                op("return", "RETURN", [const(0), read]),
            ],
        ),
    ]


def swap_loop():
    a, b, again = var("a", 1), var("b", 2), var("again", 3)
    preds = [pred(0, 0, 0), pred(1, 1, 1)]
    return [
        block(0, [], [edge(0, 1, 0)]),
        block(
            1,
            [
                phi("a", a, [const(11), b], preds),
                phi("b", b, [const(22), a], preds),
                phi("again", again, [const(1), const(0)], preds),
                op("write-a", "STORE", [SID, const(0), a]),
                op("write-b", "STORE", [SID, const(1), b]),
                guard("again-branch", again, 1, 2),
            ],
            [edge(0, 2, 0), edge(1, 1, 1)],
        ),
        block(2, [op("return", "RETURN", [const(0), a])]),
    ]


class MemoryPathTests(unittest.TestCase):
    def run_path(self, blocks, seeds=None, budget=None, follow_cfg=True):
        memory = ByteMemory("fixture", "big", {"ram": RAM}, {})
        return evaluate_memory(
            *capture(blocks),
            {} if seeds is None else seeds,
            memory,
            spaces={1: "ram"},
            budget=MemoryBudget() if budget is None else budget,
            follow_cfg=follow_cfg,
        )

    def test_selected_edge_preserves_correlated_pointer_and_memory(self):
        for flag, branch, slot, pointer, value in ((1, 1, 1, 6, 0x1234), (0, 2, 0, 8, 0x5678)):
            with self.subTest(flag=flag):
                result = self.run_path(diamond(), {0: flag})
                self.assertEqual((result.status, result.return_value), ("RETURN", value))
                self.assertEqual(result.history, (0, branch, 3))
                self.assertEqual(result.edges, ((0, flag, branch, 0), (branch, 0, 3, slot)))
                self.assertEqual(
                    result.events, (("ram", "WRITE", pointer, 2), ("ram", "READ", pointer, 2))
                )
                self.assertEqual(result.memory.read_int("ram", pointer, 2), value)
                self.assertIsNone(result.memory.read_int("ram", 14 - pointer, 2))
                self.assertEqual(result.dispatched, 5)
                self.assertTrue(result.scope.follow_cfg)

    def test_unknown_guard_does_not_invent_a_path(self):
        blocks = diamond()
        blocks[0]["ops"].insert(0, op("prefix", "STORE", [SID, const(0), const(99)]))
        result = self.run_path(blocks)
        self.assertEqual((result.status, result.dispatched), ("UNKNOWN_GUARD", 2))
        self.assertEqual(result.history, (0,))
        self.assertEqual(result.edges, ())
        self.assertEqual(result.events, (("ram", "WRITE", 0, 1),))
        self.assertEqual(result.memory.read("ram", 0, 1), (99,))
        self.assertFalse(result.return_reached)

    def test_loop_phis_are_parallel_and_memory_follows_same_path(self):
        result = self.run_path(swap_loop())
        self.assertEqual((result.status, result.return_value), ("RETURN", 22))
        self.assertEqual(result.history, (0, 1, 1, 2))
        self.assertEqual(result.edges, ((0, 0, 1, 0), (1, 1, 1, 1), (1, 0, 2, 0)))
        self.assertEqual(result.memory.read("ram", 0, 3), (22, None, 11))
        self.assertEqual(result.events, (("ram", "WRITE", 0, 1), ("ram", "WRITE", 2, 1)) * 2)
        self.assertEqual(result.dispatched, 13)

    def test_phi_budget_rejects_whole_group_before_any_update(self):
        result = self.run_path(swap_loop(), budget=MemoryBudget(operations=2))
        self.assertEqual((result.status, result.dispatched, result.values), ("OP_LIMIT", 0, ()))
        self.assertEqual(result.events, ())
        result = self.run_path(swap_loop(), budget=MemoryBudget(operations=8))
        self.assertEqual((result.status, result.dispatched), ("OP_LIMIT", 6))
        self.assertEqual(dict(result.values), {"a": 11, "b": 22, "again": 1})
        self.assertEqual(result.memory.read("ram", 0, 3), (11, None, 22))
        self.assertEqual(result.history, (0, 1, 1))

    def test_block_budget_bounds_empty_cycle(self):
        blocks = [block(0, [], [edge(0, 0, 0)])]
        result = self.run_path(blocks, budget=MemoryBudget(blocks=3, operations=0))
        self.assertEqual((result.status, result.dispatched), ("BLOCK_LIMIT", 0))
        self.assertEqual(result.history, (0, 0, 0))
        self.assertEqual(result.edges, ((0, 0, 0, 0),) * 3)
        result = self.run_path(blocks, budget=MemoryBudget(blocks=0))
        self.assertEqual((result.status, result.history, result.edges), ("BLOCK_LIMIT", (), ()))
        result = self.run_path(blocks, follow_cfg=False)
        self.assertEqual((result.status, result.dispatched), ("UNSUPPORTED_CFG", 0))

    def test_phi_group_invalid_member_is_atomic(self):
        blocks = swap_loop()
        blocks[1]["ops"][1]["dead"] = True
        result = self.run_path(blocks)
        self.assertEqual(
            (result.status, result.dispatched, result.values), ("UNSUPPORTED_DEAD", 0, ())
        )
        self.assertEqual(result.events, ())

    def test_unselected_definition_does_not_need_to_be_available(self):
        blocks = diamond()
        x, y = var("left-p", 10), var("right-p", 11)
        blocks[1]["ops"].append(op("left-p", "COPY", [const(3)], x))
        blocks[2]["ops"].append(op("right-p", "COPY", [const(4)], y))
        blocks[3]["ops"][0]["inputs"] = [y, x]
        self.assertEqual(self.run_path(blocks, {0: 1}).return_value, 0x1234)
        self.assertEqual(self.run_path(blocks, {0: 0}).return_value, 0x5678)
        blocks[3]["ops"][0]["inputs"] = [x, y]
        result = self.run_path(blocks, {0: 1})
        self.assertEqual(result.status, "UNSUPPORTED_DEFINITION")
        self.assertEqual(result.events, (("ram", "WRITE", 6, 2),))

    def test_explicit_branch_and_shape(self):
        target = {"space": "ram", "offset": "100", "size": 1}
        ret = block(1, [op("return", "RETURN", [const(0), const(7)])])
        branch = op("branch", "BRANCH", [target])
        blocks = [block(0, [branch], [edge(0, 1, 0)]), ret]
        result = self.run_path(blocks)
        self.assertEqual((result.status, result.return_value, result.dispatched), ("RETURN", 7, 2))
        self.assertEqual(result.edges, ((0, 0, 1, 0),))
        for changed, expected in (
            ({**branch, "inputs": []}, "UNSUPPORTED_SHAPE"),
            ({**branch, "inputs": [param(0)]}, "UNSUPPORTED_VARNODE"),
            ({**branch, "inputs": [{**target, "param": 0}]}, "UNSUPPORTED_VARNODE"),
            ({**branch, "output": var("branch", 2)}, "UNSUPPORTED_SHAPE"),
        ):
            result = self.run_path([block(0, [changed], [edge(0, 1, 0)]), ret])
            self.assertEqual((result.status, result.edges), (expected, ()))
        self.assertEqual(self.run_path([block(0, [branch])]).status, "UNSUPPORTED_SHAPE")
        blocks = diamond()
        blocks[0]["ops"][0]["inputs"][1] = param(0, 2)
        self.assertEqual(self.run_path(blocks, {0: 1}).status, "UNSUPPORTED_SHAPE")

    def test_phi_entry_and_shape(self):
        result = self.run_path([block(0, [phi("p", var("p", 8), [], [])])])
        self.assertEqual((result.status, result.dispatched), ("UNKNOWN_PHI_EDGE", 0))
        for mutate, expected in (
            (lambda p: p.update(output=None), "UNSUPPORTED_SHAPE"),
            (lambda p: p["inputs"].__setitem__(1, const(3, 2)), "UNSUPPORTED_SHAPE"),
            (
                lambda p: p["inputs"].__setitem__(0, {"space": "ram", "offset": "4", "size": 1}),
                "UNSUPPORTED_VARNODE",
            ),
        ):
            blocks = diamond()
            mutate(blocks[3]["ops"][0])
            # Remove consumers if the definition's output is absent.
            blocks[3]["ops"] = blocks[3]["ops"][:1]
            result = self.run_path(blocks, {0: 1})
            self.assertEqual((result.status, result.dispatched), (expected, 2))
            self.assertEqual(result.events, (("ram", "WRITE", 6, 2),))

    def test_mode_budget_and_scope(self):
        for invalid in (-1, True):
            with self.assertRaisesRegex(ValueError, "^budget$"):
                MemoryBudget(blocks=invalid)
        with self.assertRaisesRegex(ValueError, "^CFG mode$"):
            self.run_path(diamond(), follow_cfg=1)
        single = [block(0, [op("return", "RETURN", [const(0), const(7)])])]
        first = self.run_path(single, follow_cfg=False)
        second = self.run_path(single)
        self.assertEqual((first.status, second.status), ("RETURN", "RETURN"))
        self.assertFalse(first.scope.follow_cfg)
        self.assertNotEqual(first.scope, second.scope)
        result = self.run_path(diamond(), {0: 1}, budget=MemoryBudget(blocks=2))
        self.assertEqual((result.status, result.history), ("BLOCK_LIMIT", (0, 1)))
        self.assertEqual(result.edges, ((0, 1, 1, 0), (1, 0, 3, 1)))
        self.assertEqual(result.events, (("ram", "WRITE", 6, 2),))

    def test_selected_phi_seed_and_reentry_definition_snapshot(self):
        blocks = diamond()
        blocks[3]["ops"][0]["inputs"][1] = param(1)
        result = self.run_path(blocks, {0: 1, 1: 3})
        self.assertEqual((result.status, result.return_value), ("RETURN", 0x1234))
        result = self.run_path(blocks, {0: 1})
        self.assertEqual(
            (result.status, result.events), ("UNKNOWN_ADDRESS", (("ram", "WRITE", 6, 2),))
        )
        blocks = swap_loop()
        a = blocks[1]["ops"][0]["output"]
        blocks[1]["ops"].insert(3, op("temp", "COPY", [a], var("temp", 8)))
        result = self.run_path(blocks, budget=MemoryBudget(operations=10))
        self.assertEqual((result.status, result.dispatched), ("OP_LIMIT", 10))
        self.assertEqual(dict(result.values), {"a": 22, "b": 11, "again": 0})
        self.assertEqual(result.memory.read("ram", 0, 3), (11, None, 22))

    def test_branch_target_metadata_and_guard_are_distinct(self):
        ret = block(1, [op("return", "RETURN", [const(0), const(7)])])
        result = self.run_path(
            [block(0, [op("branch", "BRANCH", [const(0)])], [edge(0, 1, 0)]), ret]
        )
        self.assertEqual((result.status, result.return_value), ("RETURN", 7))
        invalid = {"space": "register", "offset": "10", "size": 1}
        result = self.run_path(
            [block(0, [op("branch", "BRANCH", [invalid])], [edge(0, 1, 0)]), ret]
        )
        self.assertEqual((result.status, result.edges), ("UNSUPPORTED_VARNODE", ()))
        defined = {"space": "ram", "offset": "100", "size": 1, "def": "unvisited"}
        result = self.run_path(
            [
                block(0, [op("branch", "BRANCH", [defined])], [edge(0, 1, 0)]),
                ret,
                block(2, [op("unvisited", "COPY", [const(0)], defined)]),
            ]
        )
        self.assertEqual((result.status, result.edges), ("UNSUPPORTED_VARNODE", ()))
        blocks = diamond()
        blocks[0]["ops"][0]["inputs"][1] = {"space": "ram", "offset": "4", "size": 1}
        result = self.run_path(blocks)
        self.assertEqual((result.status, result.edges), ("UNSUPPORTED_VARNODE", ()))

    def test_intermediate_scalar_evidence_is_opt_in(self):
        value = var("copy", 8)
        blocks = [
            block(
                0,
                [
                    op("copy", "COPY", [const(42)], value),
                    op("return", "RETURN", [const(0), const(7)]),
                ],
            )
        ]
        default = self.run_path(blocks, follow_cfg=False)
        explicit = self.run_path(blocks)
        self.assertEqual(default.values, ())
        self.assertEqual(dict(explicit.values), {"copy": 42})
        self.assertEqual(default.return_value, explicit.return_value)
        stopped = self.run_path(blocks, follow_cfg=False, budget=MemoryBudget(operations=1))
        self.assertEqual((stopped.status, stopped.values), ("OP_LIMIT", ()))


class QualifiedScalarTests(unittest.TestCase):
    def run_op(self, code, inputs, out_width, seeds=None):
        value = var("a", 20, out_width)
        bs = [block(0, [op("a", code, inputs, value), op("r", "RETURN", [const(0), value])])]
        return evaluate_memory(
            *capture(bs),
            seeds or {},
            ByteMemory("fixture", "big", {"ram": RAM}, {}),
            spaces={1: "ram"},
            budget=MemoryBudget(),
            follow_cfg=True,
        )

    def test_equal(self):
        for width in (1, 2, 4, 8):
            limit = 2 ** (8 * width) - 1
            for a, b in ((0, 0), (0, 1), (limit, limit), (1, limit)):
                self.assertEqual(
                    self.run_op("INT_EQUAL", [const(a, width), const(b, width)], 1).return_value,
                    int(a == b),
                )

    def test_ptradd(self):
        for width in (1, 2, 4, 8):
            self.assertEqual(
                self.run_op(
                    "PTRADD", [const(5, width), const(3, width), const(4, width)], width
                ).return_value,
                17,
            )
            limit = 2 ** (8 * width) - 1
            self.assertEqual(
                self.run_op(
                    "PTRADD", [const(limit, width), const(1, width), const(4, width)], width
                ).status,
                "POINTER_OVERFLOW",
            )

    def test_zext(self):
        for a, b in ((1, 2), (1, 8), (2, 4), (4, 8)):
            v = 2 ** (8 * a) - 1
            self.assertEqual(self.run_op("INT_ZEXT", [const(v, a)], b).return_value, v)

    def test_shapes_and_unknown(self):
        for code, inputs, width in (
            ("INT_EQUAL", [const(1), const(1, 2)], 1),
            ("INT_EQUAL", [const(1), const(1)], 2),
            ("PTRADD", [const(1, 2), const(1), const(4, 2)], 2),
            ("PTRADD", [const(1, 2), const(1, 2), param(0, 2)], 2),
            ("PTRADD", [const(1, 2), const(1, 2), const(0, 2)], 2),
            ("INT_ZEXT", [const(1, 2)], 2),
        ):
            self.assertEqual(self.run_op(code, inputs, width).status, "UNSUPPORTED_SHAPE")
        for code, inputs, width in (
            ("INT_EQUAL", [param(0), const(0)], 1),
            ("PTRADD", [param(0, 2), const(1, 2), const(4, 2)], 2),
            ("INT_ZEXT", [param(0)], 2),
        ):
            self.assertEqual(self.run_op(code, inputs, width).status, "UNKNOWN_RETURN")

    def test_add_wrap(self):
        for width in (1, 2, 4, 8):
            limit = (1 << (8 * width)) - 1
            self.assertEqual(
                self.run_op("INT_ADD", [const(limit, width), const(1, width)], width).return_value,
                0,
            )
            self.assertEqual(
                self.run_op("INT_ADD", [const(2, width), const(3, width)], width).return_value, 5
            )

    def test_notequal(self):
        for width in (1, 2, 4, 8):
            self.assertEqual(
                self.run_op("INT_NOTEQUAL", [const(1, width), const(2, width)], 1).return_value, 1
            )
            self.assertEqual(
                self.run_op("INT_NOTEQUAL", [const(1, width), const(1, width)], 1).return_value, 0
            )

    def test_shapes_unknown(self):
        for code in ("INT_ADD", "INT_NOTEQUAL"):
            self.assertEqual(
                self.run_op(code, [const(1), const(1, 2)], 1).status, "UNSUPPORTED_SHAPE"
            )
            self.assertEqual(self.run_op(code, [param(0), const(1)], 1).status, "UNKNOWN_RETURN")
        self.assertEqual(
            self.run_op("INT_ADD", [const(1), const(1)], 2).status, "UNSUPPORTED_SHAPE"
        )
        self.assertEqual(
            self.run_op("INT_NOTEQUAL", [const(1), const(1)], 2).status, "UNSUPPORTED_SHAPE"
        )

    def test_unsigned_less(self):
        for w in (1, 2, 4, 8):
            m = (1 << (8 * w)) - 1
            for a, b in ((0, m), (m, 0), (m, m)):
                self.assertEqual(
                    self.run_op("INT_LESS", [const(a, w), const(b, w)], 1).return_value, int(a < b)
                )

    def test_multiply_wrap(self):
        for w in (1, 2, 4, 8):
            m = (1 << (8 * w)) - 1
            self.assertEqual(
                self.run_op("INT_MULT", [const(m, w), const(2, w)], w).return_value, m - 1
            )

    def test_cast_same_width(self):
        self.assertEqual(self.run_op("CAST", [const(255)], 1).return_value, 255)
        self.assertEqual(self.run_op("CAST", [const(255)], 2).status, "UNSUPPORTED_SHAPE")

    def test_unknown_and_malformed(self):
        for code in ("INT_LESS", "INT_MULT"):
            self.assertEqual(self.run_op(code, [param(0), const(1)], 1).status, "UNKNOWN_RETURN")
            self.assertEqual(
                self.run_op(code, [const(1), const(1, 2)], 1).status, "UNSUPPORTED_SHAPE"
            )
        self.assertEqual(
            self.run_op("INT_LESS", [const(1), const(2)], 2).status, "UNSUPPORTED_SHAPE"
        )

    def test_exact_seed_cache_modes(self):
        from theseus_semantic_evidence.memory_partition import PartitionBudget, evaluate_partition

        v, w = var("v", 10), var("w", 11)
        bs = [
            block(0, [op("v", "INT_ADD", [param(0), const(1)], v)], [edge(0, 1, 0)]),
            block(1, [op("w", "INT_MULT", [v, const(3)], w), op("r", "RETURN", [const(0), w])]),
        ]
        memory = ByteMemory("fixture", "big", {"ram": RAM}, {})
        args = (*capture(bs), {}, memory)
        kw = {
            "spaces": {1: "ram"},
            "domains": ((0, (0, 1, 254, 255)), (99, (0, 1))),
            "budget": PartitionBudget(),
            "replay_budget": MemoryBudget(),
        }
        base = evaluate_partition(*args, **kw)
        self.assertEqual([x.return_value for x in base.cases], [3, 3, 6, 6, 253, 253, 0, 0])
        for mode in (True, "auto", "prefix"):
            self.assertEqual(evaluate_partition(*args, **kw, cache_replays=mode), base)

    def test_scalar_arity_and_missing_output(self):
        for code, n in (
            ("CAST", 1),
            ("INT_ZEXT", 1),
            ("INT_EQUAL", 2),
            ("INT_NOTEQUAL", 2),
            ("INT_LESS", 2),
            ("INT_ADD", 2),
            ("INT_MULT", 2),
            ("PTRADD", 3),
        ):
            inputs = [const(1)] * n
            self.assertEqual(self.run_op(code, inputs + [const(1)], 1).status, "UNSUPPORTED_SHAPE")
            raw, record = capture([block(0, [op("x", code, inputs)])])
            result = evaluate_memory(
                raw,
                record,
                {},
                ByteMemory("fixture", "big", {"ram": RAM}, {}),
                spaces={1: "ram"},
                budget=MemoryBudget(),
                follow_cfg=True,
            )
            self.assertEqual(result.status, "UNSUPPORTED_SHAPE")

    def test_ptradd_boundaries_and_literal_metadata(self):
        for inputs, expected in (
            ([const(250), const(1), const(5)], ("RETURN", 255)),
            ([const(250), const(1), const(6)], ("POINTER_OVERFLOW", None)),
            ([const(250), param(1), const(5)], ("UNKNOWN_RETURN", None)),
            ([const(250), const(0), const(256)], ("UNSUPPORTED_SHAPE", None)),
            ([const(250), const(0), {**const(5), "param": 0}], ("UNSUPPORTED_SHAPE", None)),
        ):
            r = self.run_op("PTRADD", inputs, 1)
            self.assertEqual((r.status, r.return_value), expected)
        r = self.run_op("PTRADD", [const(10), const(2), const(3)], 2)
        self.assertEqual(r.status, "UNSUPPORTED_SHAPE")

    def test_binary_unknown_second_operand_and_bounds(self):
        for code in ("INT_ADD", "INT_MULT", "INT_EQUAL", "INT_NOTEQUAL", "INT_LESS"):
            self.assertEqual(self.run_op(code, [const(1), param(0)], 1).status, "UNKNOWN_RETURN")
        self.assertEqual(self.run_op("INT_ZEXT", [const(1, 4)], 2).status, "UNSUPPORTED_SHAPE")
        self.assertEqual(self.run_op("CAST", [param(0)], 1).status, "UNKNOWN_RETURN")

    def test_scalar_pointer_overflow_retains_memory_prefix(self):
        v = var("v", 10)
        bs = [
            block(
                0,
                [
                    op("s", "STORE", [SID, const(2), const(12)]),
                    op("v", "PTRADD", [const(255), const(1), const(1)], v),
                    op("r", "RETURN", [const(0), v]),
                ],
            )
        ]
        r = evaluate_memory(
            *capture(bs),
            {},
            ByteMemory("fixture", "big", {"ram": RAM}, {}),
            spaces={1: "ram"},
            budget=MemoryBudget(),
        )
        self.assertEqual(
            (r.status, r.dispatched, r.events, r.return_reached),
            ("POINTER_OVERFLOW", 2, (("ram", "WRITE", 4, 1),), False),
        )
        self.assertEqual(r.memory.read_int("ram", 4, 1), 12)

    def test_constant_definition_cannot_be_a_pointer_scale(self):
        scale = {**const(5), "def": "scale"}
        v = var("v", 10)
        calc = op("v", "PTRADD", [const(10), const(2), scale], v)
        definition = op("scale", "COPY", [const(5)], scale)
        initial = ByteMemory("fixture", "big", {"ram": RAM}, {})
        for ops, expected in (
            ([calc, definition], "UNSUPPORTED_DEFINITION"),
            ([definition, calc], "UNSUPPORTED_VARNODE"),
        ):
            r = evaluate_memory(
                *capture([block(0, ops)]), {}, initial, spaces={1: "ram"}, budget=MemoryBudget()
            )
            self.assertEqual((r.status, r.events, r.memory), (expected, (), initial))
