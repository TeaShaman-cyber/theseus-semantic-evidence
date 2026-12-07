"""Prefix replay must preserve complete finite-domain evidence."""

import unittest
from unittest.mock import patch

from test_memory_path import (
    RAM,
    SID,
    block,
    capture,
    const,
    diamond,
    edge,
    op,
    param,
    swap_loop,
    var,
)

from theseus_semantic_evidence.memory import ByteMemory
from theseus_semantic_evidence.memory_evaluator import MemoryBudget, _execute_block
from theseus_semantic_evidence.memory_partition import PartitionBudget, evaluate_partition


def grouped():
    return [
        block(0, [op("save", "COPY", [param(0, 2)], var("save", 1, 2))], [edge(0, 1, 0)]),
        block(1, [op("store", "STORE", [SID, const(2), var("save", 1, 2)])], [edge(0, 2, 0)]),
        block(2, [op("ret", "RETURN", [const(0), var("save", 1, 2)])]),
    ]


class PrefixTests(unittest.TestCase):
    def compare(self, bs, domains, cap=16, budget=None, replay=None, seeds=None):
        initial = ByteMemory("fixture", "little", {"ram": RAM}, {("ram", 0): 23})
        args = (*capture(bs), seeds or {}, initial)
        kw = {
            "spaces": {1: "ram"},
            "domains": domains,
            "budget": PartitionBudget() if budget is None else budget,
            "replay_budget": MemoryBudget() if replay is None else replay,
        }
        baseline = evaluate_partition(*args, **kw)
        with patch(
            "theseus_semantic_evidence.memory_prefix._execute_block", wraps=_execute_block
        ) as call:
            actual = evaluate_partition(*args, **kw, cache_replays="prefix", prefix_nodes=cap)
        self.assertEqual(actual, baseline)
        self.assertEqual(actual.common_return, baseline.common_return)
        self.assertEqual(dict(initial.known), {("ram", 0): 23})
        return actual, call.call_count

    def test_expiry_reuses_capacity_for_later_groups(self):
        dom = ((0, (1, 2, 3)), (99, (4, 5, 6)))
        for cap, calls in ((0, 27), (1, 21), (2, 15), (3, 9), (9, 9)):
            with self.subTest(cap=cap):
                r, n = self.compare(grouped(), dom, cap)
                self.assertEqual(n, calls)
                self.assertEqual(r.operations, 27)

    def test_late_distinct_returns_share_only_prefix(self):
        bs = [
            block(0, [op("w", "STORE", [SID, const(2), const(7)])], [edge(0, 1, 0)]),
            block(1, [op("ret", "RETURN", [const(0), param(0)])]),
        ]
        r, n = self.compare(bs, ((0, (1, 2, 3)),), 1)
        self.assertEqual(n, 4)
        self.assertEqual([x.return_value for x in r.cases], [1, 2, 3])

    def test_phi_and_noncontiguous_guard_classes(self):
        self.compare(swap_loop(), ((99, (0, 1, 2)),), 4)
        for cap in (0, 1, 2, 16):
            self.compare(diamond(), ((0, (1, 0, 2, 256, 255, 257)),), cap)

    def test_limits_and_empty_cycle(self):
        for cap in (0, 1, 8):
            for budget in (
                PartitionBudget(operations=7),
                PartitionBudget(blocks=4),
                PartitionBudget(cases=0),
                PartitionBudget(),
            ):
                self.compare(grouped(), ((0, (1, 2)), (99, (4, 5))), cap, budget)
            self.compare(
                [block(0, [], [edge(0, 0, 0)])], ((99, (1, 2)),), cap, replay=MemoryBudget(blocks=5)
            )
            self.compare(grouped(), ((0, (1, 2)),), cap, replay=MemoryBudget(operations=0))
            self.compare(grouped(), ((0, (1, 2)),), cap, replay=MemoryBudget(blocks=0))

    def test_bad_cap(self):
        for cap in (-1, True, 1.5, None):
            with self.assertRaisesRegex(ValueError, "prefix nodes"):
                evaluate_partition(
                    *capture(diamond()),
                    {},
                    ByteMemory("fixture", "big", {"ram": RAM}, {}),
                    spaces={1: "ram"},
                    domains=(),
                    budget=PartitionBudget(),
                    replay_budget=MemoryBudget(),
                    cache_replays="prefix",
                    prefix_nodes=cap,
                )
