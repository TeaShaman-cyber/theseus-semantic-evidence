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
    guard,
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
        with (
            patch(
                "theseus_semantic_evidence.memory_prefix._execute_block", wraps=_execute_block
            ) as call,
            patch(
                "theseus_semantic_evidence.memory_evaluator._execute_block", wraps=_execute_block
            ) as direct,
        ):
            actual = evaluate_partition(*args, **kw, cache_replays="prefix", prefix_nodes=cap)
        self.assertEqual(actual, baseline)
        self.assertEqual(actual.common_return, baseline.common_return)
        self.assertEqual(dict(initial.known), {("ram", 0): 23})
        return actual, call.call_count + direct.call_count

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

    def test_guard_class_reuse_and_missing_seed(self):
        r, n = self.compare(diamond(), ((0, (1, 2, 255)),), 16)
        self.assertEqual(n, 3)
        self.assertEqual([x.return_value for x in r.cases], [0x1234] * 3)
        r, n = self.compare(diamond(), ((99, (1, 2)),), 16)
        self.assertEqual(n, 1)
        self.assertEqual([x.status for x in r.cases], ["UNKNOWN_GUARD"] * 2)

    def test_missing_return(self):
        r, n = self.compare([block(0, [])], ((99, (1, 2)),))
        self.assertEqual(n, 1)
        self.assertEqual([x.status for x in r.cases], ["MISSING_RETURN"] * 2)

    def test_fixed_seed_and_three_dimensions(self):
        bs = [
            block(
                0,
                [
                    op("save", "COPY", [param(0)], var("save", 1)),
                    op("ret", "RETURN", [const(0), param(1)]),
                ],
            )
        ]
        r, n = self.compare(bs, ((1, (4, 5)), (2, (6, 7)), (3, (8, 9))), 1, seeds={0: 12})
        self.assertEqual(n, 2)
        self.assertEqual([x.return_value for x in r.cases], [4] * 4 + [5] * 4)

    def test_cap_validation_and_default_contract(self):
        from inspect import signature

        self.assertEqual(signature(evaluate_partition).parameters["prefix_nodes"].default, 4096)
        with self.assertRaisesRegex(ValueError, "^prefix nodes$"):
            evaluate_partition(
                *capture(diamond()),
                {},
                ByteMemory("fixture", "big", {"ram": RAM}, {}),
                spaces={1: "ram"},
                domains=(),
                budget=PartitionBudget(),
                replay_budget=MemoryBudget(),
                prefix_nodes=-1,
            )

    def test_retention_and_rank_boundary(self):
        from dataclasses import replace

        from theseus_semantic_evidence.memory_evaluator import _prepare_memory
        from theseus_semantic_evidence.memory_prefix import _PrefixCache

        raw, rec = capture(grouped())
        initial = ByteMemory("fixture", "big", {"ram": RAM}, {})
        packet, scope = _prepare_memory(raw, rec, {}, initial, {1: "ram"}, MemoryBudget(), True)
        domains = ((0, (1, 2)), (99, (4, 5)), (100, (6, 7)))
        cache = _PrefixCache(packet, scope, domains, 3, 8)
        self.assertEqual(cache.root.token, 0)
        self.assertEqual(cache.serial, 0)
        self.assertEqual(cache.coordinates[0].stride, 4)
        cache.replay(replace(scope, seeds=((0, 1), (99, 4), (100, 6))), 0)
        self.assertEqual(sorted(n.token for n in cache.entries.values()), [1, 2, 3])
        self.assertEqual(len(cache.entries), 3)
        self.assertEqual({expiry for expiry, _, _ in cache.expiry}, {3})
        cache.replay(replace(scope, seeds=((0, 2), (99, 4), (100, 6))), 4)
        self.assertEqual(sorted(n.token for n in cache.entries.values()), [4, 5, 6])
        self.assertEqual({expiry for expiry, _, _ in cache.expiry}, {7})
        # A two-case prefix can reuse, a one-case prefix cannot.
        for cap, n in ((1, 0), (2, 3)):
            c = _PrefixCache(packet, scope, domains, 3, cap)
            c.replay(replace(scope, seeds=((0, 1), (99, 4), (100, 6))), 0)
            self.assertEqual(len(c.entries), n)
        # Exact terminal key cannot recur even when more cases are admitted.
        packet, scope = _prepare_memory(
            *capture([block(0, [op("r", "RETURN", [const(0), param(0)])])]),
            {},
            initial,
            {1: "ram"},
            MemoryBudget(),
            True,
        )
        c = _PrefixCache(packet, scope, ((0, (1, 2)),), 3, 2)
        c.replay(replace(scope, seeds=((0, 1),)), 0)
        self.assertEqual(len(c.entries), 0)

    def test_interleaved_exact_values_with_live_intervals(self):
        # The first exact-value entry remains live when the other value is
        # encountered: expiry alone is not a substitute for exact key equality.
        bs = [block(0, [op("ret", "RETURN", [const(0), param(0)])])]
        r, n = self.compare(bs, ((99, (4, 5)), (0, (1, 2))), 8)
        self.assertEqual(n, 2)
        self.assertEqual([x.return_value for x in r.cases], [1, 2, 1, 2])

    def test_truncated_case_cap_does_not_admit_unreachable_reuse(self):
        r, n = self.compare(
            diamond(), ((0, (1, 0, 256, 257, 2)),), 1, budget=PartitionBudget(cases=4)
        )
        self.assertEqual(n, 7)
        self.assertEqual(r.unvisited, 1)

    def test_expiry_uses_last_permitted_repeat_not_full_domain(self):
        r, n = self.compare(
            diamond(), ((0, (1, 2, 0, 256, 257, 3)),), 1, budget=PartitionBudget(cases=5)
        )
        self.assertEqual(n, 9)
        self.assertEqual(r.unvisited, 1)

    def test_bounded_last_rank_against_explicit_product(self):
        from itertools import product

        from theseus_semantic_evidence.memory_prefix import _last_rank_within

        # All nonempty subsets of each small coordinate, with noncontiguous digits.
        domains = ((0,), (1,), (2,), (0, 1), (0, 2), (1, 2), (0, 1, 2))
        for words in product(domains, repeat=3):
            ranks = [9 * a + 3 * b + c for a, b, c in product(*words)]
            for cap in range(1, 29):
                expected = max((x for x in ranks if x < cap), default=-1)
                self.assertEqual(_last_rank_within(words, (9, 3, 1), cap), expected)

    def test_truncated_product_respects_prior_exact_observation(self):
        # A first block observes an exact value; later guard classification
        # must not broaden that restriction at the cap boundary.
        bs = [
            block(0, [op("save", "COPY", [param(0)], var("save", 1))], [edge(0, 1, 0)]),
            block(1, [guard("g", param(0), 2, 3)], [edge(0, 3, 0), edge(1, 2, 0)]),
            block(2, [op("r2", "RETURN", [const(0), var("save", 1)])]),
            block(3, [op("r3", "RETURN", [const(0), const(0)])]),
        ]
        for cap in (3, 4, 5, 6):
            self.compare(bs, ((99, (0, 1)), (0, (1, 0, 2))), 8, budget=PartitionBudget(cases=cap))

    def test_bounded_rank_rejects_mismatched_coordinates(self):
        from theseus_semantic_evidence.memory_prefix import _last_rank_within

        for choices, strides in ((((0,),), (1, 2)), (((0,), (1,)), (1,))):
            with self.assertRaises(ValueError):
                _last_rank_within(choices, strides, 3)

    def test_last_case_never_computes_new_retention_bounds(self):
        from dataclasses import replace

        from theseus_semantic_evidence.memory_evaluator import _prepare_memory
        from theseus_semantic_evidence.memory_prefix import _PrefixCache

        initial = ByteMemory("fixture", "big", {"ram": RAM}, {})
        packet, scope = _prepare_memory(
            *capture(diamond()), {}, initial, {1: "ram"}, MemoryBudget(), True
        )
        cache = _PrefixCache(packet, scope, ((0, (1, 2)),), 3, 1)
        with patch.object(cache, "_refine", side_effect=AssertionError("no future case")):
            cache.replay(replace(scope, seeds=((0, 1),)), 0)
        self.assertEqual(len(cache.entries), 0)

    def test_bounded_expiry_preserves_ancestor_exact_and_guard_constraints(self):
        from dataclasses import replace

        from theseus_semantic_evidence.memory_evaluator import _prepare_memory
        from theseus_semantic_evidence.memory_prefix import _PrefixCache

        initial = ByteMemory("fixture", "big", {"ram": RAM}, {})
        domains = ((99, (0, 1, 2)), (0, (1, 2, 0)))
        exact_first = [
            block(0, [op("save", "COPY", [param(0)], var("save", 1))], [edge(0, 1, 0)]),
            block(1, [guard("g", param(0), 2, 3)], [edge(0, 3, 0), edge(1, 2, 0)]),
            block(2, [op("r", "RETURN", [const(0), var("save", 1)])]),
            block(3, [op("r0", "RETURN", [const(0), const(0)])]),
        ]
        guard_first = [
            block(0, [guard("g", param(0), 1, 3)], [edge(0, 3, 0), edge(1, 1, 0)]),
            block(1, [op("save", "COPY", [param(0)], var("save", 1))], [edge(0, 2, 0)]),
            block(2, [op("r", "RETURN", [const(0), var("save", 1)])]),
            block(3, [op("r0", "RETURN", [const(0), const(0)])]),
        ]
        for bs, expected in ((exact_first, {1: 3, 2: 3, 3: 3}), (guard_first, {1: 4, 2: 3, 3: 3})):
            packet, scope = _prepare_memory(
                *capture(bs), {}, initial, {1: "ram"}, MemoryBudget(), True
            )
            cache = _PrefixCache(packet, scope, domains, 8, 5)
            cache.replay(replace(scope, seeds=((0, 1), (99, 0))), 0)
            self.assertEqual({serial: expiry for expiry, serial, _ in cache.expiry}, expected)

    def test_no_prefix_preparation_when_reuse_impossible(self):
        for domains, cap, case_cap in (
            (((0, (1, 2)),), 0, 16),
            (((0, (1, 2)),), 8, 0),
            (((0, (1, 2)),), 8, 1),
            (((0, (1,)),), 8, 16),
            ((), 8, 16),
        ):
            with (
                self.subTest(domains=domains, cap=cap, case_cap=case_cap),
                patch(
                    "theseus_semantic_evidence.memory_partition._PrefixCache",
                    side_effect=AssertionError("impossible reuse"),
                ),
                patch(
                    "theseus_semantic_evidence.memory_partition._seed_kinds",
                    side_effect=AssertionError("no whole-cache scan"),
                ),
            ):
                self.compare(grouped(), domains, cap, budget=PartitionBudget(cases=case_cap))
