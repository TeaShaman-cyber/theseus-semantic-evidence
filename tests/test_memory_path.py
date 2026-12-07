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
