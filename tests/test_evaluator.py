"""Bounded fixture replay, not execution of arbitrary machine code."""

import hashlib
import json
import unittest
from pathlib import Path

from theseus_semantic_evidence.evaluator import evaluate

FIXTURES = Path(__file__).parent / "fixtures/cfg"
MANIFEST = json.loads((FIXTURES / "manifest.json").read_text())
WORDS = [1, 7, 23, 42, 99, 111, 200, 0xFFFFFFFF]
MEMORY = {("ram", 0x2000 + 4 * i, 4): v for i, v in enumerate(WORDS)}
SPACES = {0x1B1: "ram"}


def capture(name):
    filename = name + ".bin.packet.json"
    return (FIXTURES / filename).read_bytes(), MANIFEST["packets"][filename]


def run(name, seeds, memory=MEMORY, *, spaces=SPACES, limit=32):
    return evaluate(*capture(name), seeds, memory, spaces=spaces, limit=limit)


class EvaluatorTests(unittest.TestCase):
    def test_join_uses_incoming_slot_and_explicit_guard(self):
        for delta in (4, 8, 12, 16):
            for flag in (0, 1):
                address = 0x2000 + (4 if flag else delta)
                with self.subTest(delta=delta, flag=flag):
                    result = run("join", {0: 0x2000, 1: 0x2000 + delta, 2: flag})
                    self.assertEqual(result.status, "RETURN")
                    self.assertEqual(result.return_value, MEMORY["ram", address, 4])
                    self.assertEqual(result.reads, [("ram", "READ", address, 4)])
                    self.assertEqual(result.history, [0, 1, 2] if flag else [0, 2])

    def test_loop_uses_current_definitions_and_modular_values(self):
        for count in range(9):
            with self.subTest(count=count):
                result = run("loop", {0: 0x2000, 1: count})
                self.assertEqual(result.status, "RETURN")
                self.assertEqual(result.return_value, sum(WORDS[:count]) % 2**32)
                self.assertEqual(
                    result.reads, [("ram", "READ", 0x2000 + 4 * i, 4) for i in range(count)]
                )
                self.assertEqual(result.history, [0] + [1, 2] * count + [1, 3])

    def test_swap_and_unknown(self):
        for a, b in ((7, 23), (0xFFFFFFFF, 0x80000000)):
            for count in range(9):
                expected = ((b + 2 * a) if count % 2 else (a + 2 * b)) % 2**32
                with self.subTest(a=a, b=b, count=count):
                    r = run("swap_mov", {0: a, 1: b, 2: count})
                    self.assertEqual((r.status, r.return_value), ("RETURN", expected))
                    r = run("swap", {0: a, 1: b, 2: count})
                    self.assertEqual(
                        (r.status, r.return_value),
                        ("UNKNOWN_RETURN", None) if count else ("RETURN", expected),
                    )

    def test_missing_values_and_limits(self):
        self.assertEqual(run("loop", {0: 0x2000}).status, "UNKNOWN_GUARD")
        self.assertEqual(run("loop", {1: 1}).status, "UNKNOWN_ADDRESS")
        self.assertEqual(run("loop", {0: 0x2000, 1: 1}, {}).status, "UNKNOWN_RETURN")
        result = run("loop", {0: 0x2000, 1: 8}, limit=3)
        self.assertEqual(
            (result.status, result.return_value, result.history, result.reads),
            ("BLOCK_LIMIT", None, [0, 1, 2], [("ram", "READ", 0x2000, 4)]),
        )
        result = run("loop", {0: 0x2000, 1: 8}, limit=0)
        self.assertEqual((result.status, result.history, result.reads), ("BLOCK_LIMIT", [], []))

    def test_space_mapping_is_explicit(self):
        seeds = {0: 0x2000, 1: 1}
        self.assertEqual(run("loop", seeds, spaces={}).status, "UNKNOWN_SPACE")
        result = run("loop", seeds, {("data", 0x2000, 4): 123}, spaces={0x1B1: "data"})
        self.assertEqual(
            (result.status, result.return_value, result.reads),
            ("RETURN", 123, [("data", "READ", 0x2000, 4)]),
        )

    def test_digest_required(self):
        raw, record = capture("loop")
        with self.assertRaisesRegex(ValueError, "^capture digest$"):
            evaluate(raw + b" ", record, {}, {}, spaces=SPACES)

    def test_path_outcome_separates_return_reachability_from_value_knowledge(self):
        known = run("loop", {0: 0x2000, 1: 0})
        unknown = run("loop", {0: 0x2000, 1: 1}, {})
        stopped = run("loop", {0: 0x2000, 1: 1}, limit=1)

        self.assertEqual((known.status, known.path_outcome), ("RETURN", "RETURN_REACHED"))
        self.assertEqual(
            (unknown.status, unknown.path_outcome), ("UNKNOWN_RETURN", "RETURN_REACHED")
        )
        self.assertEqual((stopped.status, stopped.path_outcome), ("BLOCK_LIMIT", "INCOMPLETE"))

    def test_path_outcome_records_malformed_return_instruction_reached(self):
        def bad_return(packet):
            packet["blocks"][-1]["ops"][-1]["inputs"].pop()

        result = self.changed("loop", bad_return, {0: 0x2000, 1: 0})
        self.assertEqual(
            (result.status, result.path_outcome),
            ("UNSUPPORTED_SHAPE", "RETURN_REACHED"),
        )

    def test_incomplete_result_preserves_prefix_reads_before_unsupported_operation(self):
        raw, record = capture("loop")
        packet = json.loads(raw)
        packet["blocks"][2]["ops"][1]["code"] = "TRAP"
        payload = json.dumps(packet).encode()
        result = evaluate(
            payload,
            {**record, "sha256": hashlib.sha256(payload).hexdigest()},
            {0: 0x2000, 1: 1},
            MEMORY,
            spaces=SPACES,
        )

        self.assertEqual((result.status, result.path_outcome), ("UNSUPPORTED_OP", "INCOMPLETE"))
        self.assertEqual(result.history, [0, 1, 2])
        self.assertEqual(result.reads, [("ram", "READ", 0x2000, 4)])

    def test_unsupported_operation_with_unknown_argument(self):
        raw, record = capture("swap")
        p = json.loads(raw)
        p["blocks"][0]["ops"][-1]["code"] = "CUSTOM"
        raw = json.dumps(p).encode()
        result = evaluate(
            raw,
            {**record, "sha256": hashlib.sha256(raw).hexdigest()},
            {0: 7, 1: 23, 2: 0},
            {},
            spaces=SPACES,
        )
        self.assertEqual((result.status, result.return_value), ("UNSUPPORTED_OP", None))

    def changed(self, name, change, seeds, memory=MEMORY):
        raw, record = capture(name)
        packet = json.loads(raw)
        change(packet)
        payload = json.dumps(packet).encode()
        return evaluate(
            payload,
            {**record, "sha256": hashlib.sha256(payload).hexdigest()},
            seeds,
            memory,
            spaces=SPACES,
        )

    def test_simultaneous_phi_swap(self):
        def change(packet):
            phis = packet["blocks"][1]["ops"]
            phis[1]["inputs"][1] = dict(phis[2]["output"])
            phis[2]["inputs"][1] = dict(phis[1]["output"])

        for n in range(9):
            with self.subTest(n=n):
                r = self.changed("swap_mov", change, {0: 7, 1: 23, 2: n})
                self.assertEqual((r.status, r.return_value), ("RETURN", 37 if n % 2 else 53))

    def test_invalid_budget(self):
        for limit in (-1, True, 1.5):
            with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, "^block limit$"):
                run("loop", {}, limit=limit)

    def test_invalid_seed_and_memory_values_stay_unknown(self):
        for value in (True, -1, 2**32, 1.5):
            with self.subTest(value=value):
                self.assertEqual(run("loop", {0: 0x2000, 1: value}).status, "UNKNOWN_GUARD")
                r = run("loop", {0: 0x2000, 1: 1}, {("ram", 0x2000, 4): value})
                self.assertEqual(
                    (r.status, r.return_value, r.reads),
                    ("UNKNOWN_RETURN", None, [("ram", "READ", 0x2000, 4)]),
                )
        r = run("loop", {0: 2**64 - 3, 1: 1})
        self.assertEqual((r.status, r.reads), ("UNKNOWN_ADDRESS", []))
        r = run("loop", {0: 2**64 - 4, 1: 1}, {("ram", 2**64 - 4, 4): 17})
        self.assertEqual((r.status, r.return_value), ("RETURN", 17))

    def test_bad_arithmetic_and_phi_widths(self):
        def wrong_phi(packet):
            packet["blocks"][1]["ops"][0]["inputs"][0]["size"] = 4

        def wrong_copy(packet):
            packet["blocks"][0]["ops"][0]["inputs"][0]["size"] = 1

        def wrong_add(packet):
            packet["blocks"][2]["ops"][-1]["inputs"][-1]["size"] = 2

        for change in (wrong_phi, wrong_copy, wrong_add):
            with self.subTest(change=change.__name__):
                r = self.changed("loop", change, {0: 0x2000, 1: 1})
                self.assertEqual((r.status, r.return_value), ("UNSUPPORTED_SHAPE", None))

    def test_incomplete_control_and_data_shapes(self):
        def bad_return(p):
            p["blocks"][-1]["ops"][-1]["inputs"].pop()

        def bad_branch(p):
            p["blocks"][1]["ops"][-1]["inputs"].clear()

        def bad_add(p):
            p["blocks"][2]["ops"][1]["inputs"].pop()

        def missing_phi_output(p):
            # Remove the output and all uses of its definition.
            op = p["blocks"][1]["ops"][0]
            op.pop("output")
            for b in p["blocks"]:
                for use in b["ops"]:
                    for v in use["inputs"]:
                        if v.get("def") == op["id"]:
                            v.pop("def")

        for name, change, seeds in (
            ("loop", bad_return, {0: 0x2000, 1: 0}),
            ("join", bad_branch, {0: 0x2000, 1: 0x2004, 2: 1}),
            ("loop", bad_add, {0: 0x2000, 1: 1}),
            ("loop", missing_phi_output, {0: 0x2000, 1: 1}),
        ):
            with self.subTest(change=change.__name__):
                self.assertEqual(self.changed(name, change, seeds).status, "UNSUPPORTED_SHAPE")

    def test_missing_successor_and_entry_phi(self):
        raw, record = capture("loop")
        original = json.loads(raw)
        op = original["blocks"][0]["ops"][0]
        for phi in (False, True):
            packet = json.loads(raw)
            packet["blocks"] = [
                {
                    "id": 0,
                    "start": "00001000",
                    "edges": [],
                    "ops": [{**op, "code": "MULTIEQUAL", "inputs": [], "preds": []} if phi else op],
                }
            ]
            payload = json.dumps(packet).encode()
            r = evaluate(
                payload,
                {**record, "sha256": hashlib.sha256(payload).hexdigest()},
                {},
                {},
                spaces=SPACES,
            )
            self.assertEqual(
                (r.status, r.history), ("UNKNOWN_PHI_EDGE" if phi else "UNKNOWN_SUCCESSOR", [0])
            )

    def test_comparison_shape_rejected(self):
        def wrong_size(p):
            p["blocks"][0]["ops"][0]["inputs"][1]["size"] = 2

        r = self.changed("join", wrong_size, {0: 0x2000, 1: 0x2004, 2: 1})
        self.assertEqual(r.status, "UNSUPPORTED_SHAPE")

    def test_control_operations_cannot_define_data(self):
        for block_index, seeds in (
            (0, {0: 0x2000, 1: 0x2004, 2: 1}),
            (1, {0: 0x2000, 1: 0x2004, 2: 1}),
            (2, {0: 0x2000, 1: 0x2004, 2: 0}),
        ):

            def change(p, index=block_index):
                op = p["blocks"][index]["ops"][-1]
                op["output"] = {"space": "unique", "offset": "deadbeef", "size": 4, "def": op["id"]}

            with self.subTest(block=block_index):
                self.assertEqual(self.changed("join", change, seeds).status, "UNSUPPORTED_SHAPE")

    def test_unknown_space_id_never_uses_invalid_mapping_key(self):
        raw, record = capture("loop")
        p = json.loads(raw)
        p["blocks"][2]["ops"][0]["inputs"][0]["offset"] = "100000000"
        raw = json.dumps(p).encode()
        r = evaluate(
            raw,
            {**record, "sha256": hashlib.sha256(raw).hexdigest()},
            {0: 0x2000, 1: 1},
            MEMORY,
            spaces={None: "ram"},
        )
        self.assertEqual((r.status, r.reads), ("UNKNOWN_SPACE", []))

    def test_default_budget_is_exactly_32_blocks(self):
        r = evaluate(*capture("swap_mov"), {0: 7, 1: 23, 2: 15}, {}, spaces={})
        self.assertEqual((r.status, len(r.history), r.return_value), ("BLOCK_LIMIT", 32, None))
        r = run("swap_mov", {0: 7, 1: 23, 2: 15}, limit=33)
        self.assertEqual((r.status, len(r.history), r.return_value), ("RETURN", 33, 37))

    def test_equal_values_do_not_erase_assumptions(self):
        a = run("swap_mov", {0: 1, 1: 1, 2: 0})
        b = run("swap_mov", {0: 3, 1: 0, 2: 0})
        self.assertEqual(a.return_value, b.return_value)
        self.assertNotEqual(a, b)
        self.assertNotEqual(a.scope, b.scope)

    def test_scope_retains_exact_capture_and_inputs(self):
        raw, record = capture("loop")
        seeds = {0: 0x2000, 1: 1}
        memory = {("ram", 0x2000, 4): 7}
        spaces = {0x1B1: "ram"}
        r = evaluate(raw, record, seeds, memory, spaces=spaces, limit=8)
        self.assertEqual(r.scope.packet_sha256, hashlib.sha256(raw).hexdigest())
        self.assertEqual(r.scope.identity, tuple(sorted(record["identity"].items())))
        self.assertEqual(r.scope.seeds, ("[0, 8192]", "[1, 1]"))
        self.assertEqual(r.scope.memory, ('[["ram", 8192, 4], 7]',))
        self.assertEqual(r.scope.spaces, ('[433, "ram"]',))
        self.assertEqual(r.scope.limit, 8)
        seeds[1] = 2
        memory["ram", 0x2000, 4] = 99
        spaces[0x1B1] = "other"
        self.assertEqual(r.scope.seeds, ("[0, 8192]", "[1, 1]"))
        self.assertEqual(r.scope.memory, ('[["ram", 8192, 4], 7]',))
        self.assertEqual(r.scope.spaces, ('[433, "ram"]',))
        with self.assertRaises(AttributeError):
            r.scope.limit = 9

    def test_scope_distinguishes_capture_mapping_memory_and_budget(self):
        a = run("swap_mov", {0: 1, 1: 1, 2: 0})
        self.assertEqual(a, run("swap_mov", {2: 0, 1: 1, 0: 1}))
        for b in (
            run("swap_mov", {0: 1, 1: 1, 2: 0}, limit=33),
            run("swap_mov", {0: 1, 1: 1, 2: 0}, spaces={}),
            run("swap_mov", {0: 1, 1: 1, 2: 0}, {}),
        ):
            self.assertEqual(a.return_value, b.return_value)
            self.assertNotEqual(a.scope, b.scope)
        raw, record = capture("swap_mov")
        p = json.loads(raw)
        p["capture"] = "independent-capture"
        changed = json.dumps(p).encode()
        b = evaluate(
            changed,
            {
                **record,
                "identity": {**record["identity"], "capture": p["capture"]},
                "sha256": hashlib.sha256(changed).hexdigest(),
            },
            {0: 1, 1: 1, 2: 0},
            MEMORY,
            spaces=SPACES,
        )
        self.assertEqual(a.return_value, b.return_value)
        self.assertNotEqual(a.scope, b.scope)

    def test_unknown_result_retains_scope(self):
        result = run("loop", {}, limit=0)
        self.assertEqual(result.status, "BLOCK_LIMIT")
        self.assertEqual(result.scope.limit, 0)
        self.assertEqual(result.scope.seeds, ())

    def test_nonfinite_values_have_no_json_scope(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with (
                self.subTest(value=value),
                self.assertRaisesRegex(ValueError, "^scope requires finite values$"),
            ):
                run("loop", {0: 0x2000, 1: value})

    def test_scope_retains_scalar_type_even_when_result_is_unknown(self):
        a = run("loop", {0: 0x2000, 1: True})
        b = run("loop", {0: 0x2000, 1: 1.0})
        self.assertEqual(a.status, "UNKNOWN_GUARD")
        self.assertEqual(b.status, a.status)
        self.assertNotEqual(a.scope, b.scope)

    def test_scope_refuses_container_values_and_nested_keys(self):
        for seeds, memory, spaces in (
            ({0: [1]}, {}, {}),
            ({0: (1,)}, {}, {}),
            ({0: {"value": 1}}, {}, {}),
            ({}, {("ram", 0x2000, 4): [7]}, {}),
            ({}, {("ram", (0x2000,), 4): 7}, {}),
            ({}, {}, {0x1B1: ["ram"]}),
            ({}, {}, {0x1B1: ("ram",)}),
        ):
            with (
                self.subTest(seeds=seeds, memory=memory, spaces=spaces),
                self.assertRaisesRegex(ValueError, "^scope requires scalar values$"),
            ):
                evaluate(*capture("loop"), seeds, memory, spaces=spaces)

    def test_scope_refuses_nonfinite_key_components(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with (
                self.subTest(value=value),
                self.assertRaisesRegex(ValueError, "^scope requires finite values$"),
            ):
                evaluate(*capture("loop"), {}, {("ram", value, 4): 7}, spaces={})
