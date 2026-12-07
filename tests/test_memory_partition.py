"""Finite conditional replay, with explicit domain and unresolved cases."""

import unittest
from unittest.mock import patch

from test_memory_path import (
    RAM,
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
from theseus_semantic_evidence.memory_evaluator import MemoryBudget, _replay_prepared
from theseus_semantic_evidence.memory_partition import (
    PartitionBudget,
    _guard_class,
    _possible_reuse,
    _replay_key,
    _reuse_replay,
    evaluate_partition,
)


class PartitionTests(unittest.TestCase):
    def run_partition(
        self, domains, blocks=None, seeds=None, budget=None, replay=None, cache=False
    ):
        return evaluate_partition(
            *capture(diamond() if blocks is None else blocks),
            {} if seeds is None else seeds,
            ByteMemory("fixture", "big", {"ram": RAM}, {}),
            spaces={1: "ram"},
            domains=domains,
            budget=PartitionBudget() if budget is None else budget,
            replay_budget=MemoryBudget() if replay is None else replay,
            cache_replays=cache,
        )

    def test_diamond_preserves_each_memory_and_exact_nonzero_seed(self):
        result = self.run_partition(((0, (0, 7)),))
        self.assertEqual(result.domains, ((0, (0, 7)),))
        self.assertEqual(result.scope.seeds, ())
        self.assertTrue(result.scope.follow_cfg)
        self.assertEqual((result.unvisited, result.operations, result.blocks), (0, 10, 6))
        a, b = result.cases
        self.assertEqual((a.scope.seeds, b.scope.seeds), (((0, 0),), ((0, 7),)))
        self.assertEqual((a.return_value, b.return_value), (0x5678, 0x1234))
        self.assertEqual(a.memory.read_int("ram", 8, 2), 0x5678)
        self.assertIsNone(a.memory.read_int("ram", 6, 2))
        self.assertEqual(b.memory.read_int("ram", 6, 2), 0x1234)
        self.assertIsNone(b.memory.read_int("ram", 8, 2))
        self.assertEqual(dict(result.scope.initial.known), {})
        self.assertIsNone(result.common_return)

    def test_repeated_parameter_is_stable_and_common_return_is_conditional(self):
        blocks = [
            block(0, [guard("g0", param(0), 1, 2)], [edge(0, 2, 0), edge(1, 1, 0)]),
            block(1, [guard("g1", param(0), 3, 4)], [edge(0, 4, 0), edge(1, 3, 0)]),
            block(2, [guard("g2", param(0), 5, 6)], [edge(0, 6, 0), edge(1, 5, 0)]),
            block(3, [op("r3", "RETURN", [const(0), const(9)])]),
            block(4, [op("r4", "RETURN", [const(0), const(0)])]),
            block(5, [op("r5", "RETURN", [const(0), const(0)])]),
            block(6, [op("r6", "RETURN", [const(0), const(9)])]),
        ]
        result = self.run_partition(((0, (0, 2, 255)),), blocks)
        self.assertEqual(tuple(c.history for c in result.cases), ((0, 2, 6), (0, 1, 3), (0, 1, 3)))
        self.assertEqual(result.common_return, 9)
        self.assertEqual(result.unvisited, 0)

    def test_case_budget_keeps_unvisited_domain_even_when_first_returns(self):
        ret = [block(0, [op("r", "RETURN", [const(0), const(7)])])]
        result = self.run_partition(
            ((0, (1, 2)), (1, (3, 4, 5))), ret, seeds={2: 6}, budget=PartitionBudget(cases=2)
        )
        self.assertEqual(result.unvisited, 4)
        self.assertEqual(
            [x.scope.seeds for x in result.cases],
            [((0, 1), (1, 3), (2, 6)), ((0, 1), (1, 4), (2, 6))],
        )
        self.assertEqual(result.scope.seeds, ((2, 6),))
        self.assertIsNone(result.common_return)
        self.assertEqual(result.budget.cases, 2)

    def test_aggregate_operation_and_block_caps(self):
        domains = ((0, (0, 1, 2)),)
        r = self.run_partition(domains, budget=PartitionBudget(operations=7))
        self.assertEqual((r.operations, r.unvisited, r.blocks), (7, 1, 6))
        self.assertEqual([c.status for c in r.cases], ["RETURN", "OP_LIMIT"])
        self.assertEqual(r.cases[1].scope.budget.operations, 2)
        self.assertIsNone(r.common_return)
        r = self.run_partition(domains, budget=PartitionBudget(blocks=4))
        self.assertEqual((r.blocks, r.unvisited, r.operations), (4, 1, 6))
        self.assertEqual([c.status for c in r.cases], ["RETURN", "BLOCK_LIMIT"])
        self.assertEqual(r.cases[1].scope.budget.blocks, 1)
        self.assertIsNone(r.common_return)

    def test_per_replay_cap_and_unknown_are_not_completed_claims(self):
        r = self.run_partition(((0, (0, 1)),), replay=MemoryBudget(operations=1))
        self.assertEqual([c.status for c in r.cases], ["OP_LIMIT", "OP_LIMIT"])
        self.assertEqual((r.operations, r.unvisited, r.common_return), (2, 0, None))
        r = self.run_partition(())
        self.assertEqual(
            (r.cases[0].status, r.unvisited, r.common_return), ("UNKNOWN_GUARD", 0, None)
        )
        ret = [block(0, [op("r", "RETURN", [const(0), param(8)])])]
        r = self.run_partition((), ret)
        self.assertTrue(r.cases[0].return_reached)
        self.assertEqual((r.cases[0].status, r.common_return), ("UNKNOWN_RETURN", None))

    def test_zero_aggregate_budget_and_empty_domain_product(self):
        ret = [block(0, [op("r", "RETURN", [const(0), const(0)])])]
        for b in (
            PartitionBudget(cases=0),
            PartitionBudget(operations=0),
            PartitionBudget(blocks=0),
        ):
            r = self.run_partition((), ret, budget=b)
            self.assertEqual(
                (r.cases, r.unvisited, r.operations, r.blocks, r.common_return), ((), 1, 0, 0, None)
            )
        r = self.run_partition((), ret)
        self.assertEqual((len(r.cases), r.unvisited, r.common_return), (1, 0, 0))

    def test_invalid_domains_and_limits(self):
        for d, error in (
            ([(0, (1,))], "domain tuple"),
            (([0, (1,)],), "domain row"),
            (((0,),), "domain row"),
            (((0, [1]),), "domain values"),
            (((0, ()),), "domain values"),
            (((0, (1, 1)),), "domain duplicate"),
            (((0, (1,)), (0, (2,))), "domain parameter"),
            (((True, (1,)),), "domain parameter"),
            (((-1, (1,)),), "domain parameter"),
            (((2**64, (1,)),), "domain parameter"),
            (((0, (True,)),), "domain value"),
            (((0, (-1,)),), "domain value"),
            (((0, (2**64,)),), "domain value"),
        ):
            with self.subTest(d=d), self.assertRaisesRegex(ValueError, f"^{error}$"):
                self.run_partition(d)
        with self.assertRaisesRegex(ValueError, "^domain parameter$"):
            self.run_partition(((0, (1,)),), seeds={0: 1})
        with self.assertRaisesRegex(ValueError, "^assumption limit$"):
            self.run_partition(((0, (1, 2)),), replay=MemoryBudget(assumptions=4))
        for kw in ({"cases": -1}, {"operations": True}, {"blocks": -1}):
            with self.assertRaisesRegex(ValueError, "^partition budget$"):
                PartitionBudget(**kw)

    def test_exact_assumption_limit_and_uint64_endpoints(self):
        ret = [block(0, [op("r", "RETURN", [const(0), param(2**64 - 1, 8)])])]
        r = self.run_partition(
            ((2**64 - 1, (2**64 - 1,)),), ret, replay=MemoryBudget(assumptions=4)
        )
        self.assertEqual(r.common_return, 2**64 - 1)
        self.assertEqual(r.cases[0].scope.seeds, ((2**64 - 1, 2**64 - 1),))

    def assert_cached(self, domains, expected_calls, **kwargs):
        module = "theseus_semantic_evidence.memory_partition._replay_prepared"
        with patch(module, wraps=_replay_prepared) as replay:
            baseline = self.run_partition(domains, **kwargs)
            self.assertEqual(replay.call_count, len(baseline.cases))
        with patch(module, wraps=_replay_prepared) as replay:
            cached = self.run_partition(domains, cache=True, **kwargs)
            self.assertEqual(replay.call_count, expected_calls)
        self.assertEqual(cached, baseline)
        self.assertEqual(cached.common_return, baseline.common_return)
        return cached

    def test_guard_key_classes_preserve_full_scope(self):
        r = self.assert_cached(((0, (0, 1, 2, 255, 256, 2**64 - 1)), (99, (1, 2))), 3)
        self.assertEqual(len(r.cases), 12)
        self.assertEqual([x.status for x in r.cases[::2]], ["RETURN"] * 4 + ["UNKNOWN_GUARD"] * 2)
        self.assertEqual(r.cases[-1].scope.seeds, ((0, 2**64 - 1), (99, 2)))

    def test_exact_use_prevents_guard_collapse_in_both_orders(self):
        for before in (True, False):
            blocks = diamond()
            use = op("exposed", "COPY", [param(0)], var("exposed", 20))
            if before:
                blocks[0]["ops"].insert(0, use)
            else:
                blocks[1]["ops"].append(use)
            self.assert_cached(((0, (1, 2, 255)),), 3, blocks=blocks)

    def test_unused_domains_and_repeated_loop(self):
        self.assert_cached(((99, (0, 1, 2)),), 1, blocks=swap_loop())
        self.assert_cached(((99, (0, 1, 2)),), 1)

    def test_cache_key_includes_both_effective_limits(self):
        domains = ((0, (1, 2, 3)),)
        self.assert_cached(domains, 2, budget=PartitionBudget(operations=7))
        self.assert_cached(domains, 2, budget=PartitionBudget(blocks=4))
        self.assert_cached(domains, 1, budget=PartitionBudget(cases=2))
        self.assert_cached(domains, 0, budget=PartitionBudget(cases=0))

    def test_non_guard_operand_and_width_are_exact(self):
        for change in (
            lambda v: v.update(size=2),
            lambda v: v.update(space="ram"),
            lambda v: v.update(space="const"),
        ):
            blocks = diamond()
            change(blocks[0]["ops"][0]["inputs"][1])
            self.assert_cached(((0, (1, 2)),), 2, blocks=blocks)
        blocks = diamond()
        blocks[0]["ops"][0]["inputs"][0]["param"] = 0
        self.assert_cached(((0, (1, 2)),), 2, blocks=blocks)

    def test_cache_not_shared_across_calls(self):
        self.assert_cached(((0, (1, 2)),), 1)
        self.assert_cached(((0, (1, 2)),), 1, seeds={55: 12})
        self.assert_cached(((0, (1, 2)),), 1, replay=MemoryBudget(cells=0))

    def test_cache_mode_requires_bool(self):
        for bad in (0, 1, None):
            with self.assertRaisesRegex(ValueError, "^cache mode$"):
                self.run_partition((), cache=bad)

    def test_default_does_not_cache_and_unique_guard_can_cache(self):
        blocks = diamond()
        blocks[0]["ops"][0]["inputs"][1]["space"] = "unique"
        self.assert_cached(((0, (1, 2)),), 1, blocks=blocks)
        with patch(
            "theseus_semantic_evidence.memory_partition._replay_prepared", wraps=_replay_prepared
        ) as replay:
            evaluate_partition(
                *capture(blocks),
                {},
                ByteMemory("fixture", "big", {"ram": RAM}, {}),
                spaces={1: "ram"},
                domains=((0, (1, 2)),),
                budget=PartitionBudget(),
                replay_budget=MemoryBudget(),
            )
            self.assertEqual(replay.call_count, 2)

    def test_guard_with_definition_and_parameter_is_not_collapsed(self):
        blocks = diamond()
        value = var("definition", 20)
        blocks[0]["ops"].insert(0, op("definition", "COPY", [const(1)], value))
        blocks[0]["ops"][-1]["inputs"][1] = {**value, "param": 0}
        r = self.assert_cached(((0, (1, 2)),), 2, blocks=blocks)
        self.assertEqual([x.status for x in r.cases], ["UNSUPPORTED_DEFINITION"] * 2)

    def test_non_guard_only_parameter_and_repeated_guard(self):
        ret = [block(0, [op("r", "RETURN", [const(0), param(0)])])]
        self.assert_cached(((0, (1, 2)),), 2, blocks=ret)
        blocks = [
            block(0, [guard("first", param(0), 1, 2)], [edge(0, 2, 0), edge(1, 1, 0)]),
            block(1, [guard("second", param(0), 3, 4)], [edge(0, 4, 0), edge(1, 3, 0)]),
            block(2, [op("r2", "RETURN", [const(0), const(0)])]),
            block(3, [op("r3", "RETURN", [const(0), const(1)])]),
            block(4, [op("r4", "RETURN", [const(0), const(2)])]),
        ]
        self.assert_cached(((0, (0, 1, 2, 255, 256)),), 3, blocks=blocks)

    def test_guard_class_matches_formal_model(self):
        self.assertEqual(
            [_guard_class(v) for v in (0, 1, 2, 255, 256, 2**64 - 1)], [0, 1, 1, 1, None, None]
        )

    def test_replay_key_rejects_mismatched_assignment_arity(self):
        for keys, values in (((0, 1), (1,)), ((0,), (1, 2))):
            with self.assertRaises(ValueError):
                _replay_key({0: True, 1: False}, keys, values, MemoryBudget())

    def test_disabled_cache_does_not_scan_observation_keys(self):
        with patch(
            "theseus_semantic_evidence.memory_partition._seed_kinds",
            side_effect=AssertionError("disabled cache must not scan"),
        ):
            result = self.run_partition(((0, (0, 1)),))
            self.assertEqual(len(result.cases), 2)

    def test_auto_admits_only_prefixes_with_possible_reuse(self):
        domains = ((0, (0, 1, 2)), (99, (7,)))
        # First repeat is at rank 2. Two cases cannot hit, three can.
        for cap, calls, reuse in ((2, 2, 0), (3, 2, 3)):
            with self.subTest(cap=cap):
                budget = PartitionBudget(cases=cap)
                expected = self.run_partition(domains, budget=budget)
                with patch(
                    "theseus_semantic_evidence.memory_partition._reuse_replay",
                    wraps=_reuse_replay,
                ) as cache:
                    with patch(
                        "theseus_semantic_evidence.memory_partition._replay_prepared",
                        wraps=_replay_prepared,
                    ) as replay:
                        actual = self.run_partition(domains, budget=budget, cache="auto")
                        self.assertEqual(replay.call_count, calls)
                    self.assertEqual(cache.call_count, reuse)
                self.assertEqual(actual, expected)

    def test_auto_exact_domains_do_not_enter_cache(self):
        blocks = diamond()
        blocks[0]["ops"].insert(0, op("exposed", "COPY", [param(0)], var("exposed", 20)))
        with patch(
            "theseus_semantic_evidence.memory_partition._reuse_replay",
            side_effect=AssertionError("injective key cannot hit"),
        ):
            actual = self.run_partition(((0, (0, 1, 2)),), blocks=blocks, cache="auto")
        self.assertEqual(actual, self.run_partition(((0, (0, 1, 2)),), blocks=blocks))

    def test_auto_mixed_radix_and_unused_coordinate(self):
        for domains, cap, first in (
            (((0, (0, 1, 2)), (1, (4, 5, 6))), 6, 6),
            (((0, (0, 1, 2)), (1, (4, 5, 6))), 7, 6),
            (((0, (0, 1)), (99, (4, 5))), 1, 1),
            (((0, (0, 1)), (99, (4, 5))), 2, 1),
        ):
            blocks = diamond()
            for i in (1, 2):
                blocks[i]["ops"][0]["inputs"][2] = param(1, 2)
            with self.subTest(domains=domains, cap=cap):
                with patch(
                    "theseus_semantic_evidence.memory_partition._reuse_replay",
                    wraps=_reuse_replay,
                ) as cache:
                    actual = self.run_partition(
                        domains, blocks=blocks, budget=PartitionBudget(cases=cap), cache="auto"
                    )
                    self.assertEqual(bool(cache.call_count), cap > first)
                self.assertEqual(
                    actual,
                    self.run_partition(domains, blocks=blocks, budget=PartitionBudget(cases=cap)),
                )

    def test_auto_limits_do_not_create_false_hits(self):
        for budget in (
            PartitionBudget(operations=7),
            PartitionBudget(blocks=4),
            PartitionBudget(cases=0),
        ):
            domains = ((0, (1, 2)),)
            self.assertEqual(
                self.run_partition(domains, budget=budget, cache="auto"),
                self.run_partition(domains, budget=budget),
            )

    def test_auto_rejects_other_strings(self):
        for mode in ("on", "AUTO", ""):
            with self.assertRaisesRegex(ValueError, "^cache mode$"):
                self.run_partition((), cache=mode)

    def test_auto_admission_multiple_suffix_dimensions(self):
        domains = ((0, (0, 1, 2)), (1, (4, 5)), (2, (6, 7, 8)))
        kinds = {0: True, 1: False, 2: False}
        # First repeated guard is at index 2, suffix stride is 2*3.
        for cap in (0, 1, 6, 7, 12):
            self.assertIs(_possible_reuse(kinds, domains, cap), False)
        self.assertIs(_possible_reuse(kinds, domains, 13), True)

    def test_auto_admission_truncated_guard_domain(self):
        domains = ((0, (0, 1, 2, 255)),)
        self.assertIs(_possible_reuse({0: True}, domains, 2), False)
        self.assertIs(_possible_reuse({0: True}, domains, 3), True)
        self.assertIs(_possible_reuse({}, (), 10), False)
