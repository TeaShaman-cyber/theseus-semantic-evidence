import itertools
import unittest

from theseus_semantic_evidence.fusion import combine


def row(id, kind, values=(), family="a", scope="same", reason=None):
    return {
        "id": id,
        "scope": scope,
        "kind": kind,
        "values": list(values),
        "family": family,
        "reason": reason,
    }


class FusionTests(unittest.TestCase):
    def test_unknown_does_not_erase_witness(self):
        r = combine("same", [row("h", "unknown", reason="missing_def"), row("n", "witness", [37])])
        self.assertEqual(r["witnesses"], [37])
        self.assertEqual(r["status"], "OBSERVED")
        self.assertEqual(r["unknowns"], ["h"])

    def test_candidate_agreement_is_not_proof(self):
        r = combine("same", [row("a", "candidate", [37]), row("b", "candidate", [37])])
        self.assertEqual(r["status"], "CANDIDATE")
        self.assertEqual(r["bound"], None)

    def test_bound_and_witness_conflict(self):
        r = combine("same", [row("b", "bound", [53]), row("w", "witness", [37])])
        self.assertEqual(r["status"], "CONFLICT")

    def test_disagreeing_predictions_remain_visible(self):
        r = combine("same", [row("a", "candidate", [37]), row("b", "candidate", [53])])
        self.assertEqual(r["candidates"], [37, 53])
        self.assertEqual(r["status"], "CANDIDATE")

    def test_empty_bound_not_unknown(self):
        self.assertEqual(combine("same", [row("b", "bound", [])])["status"], "BOUND_EMPTY")

    def test_singleton_bound_does_not_prove_reachability(self):
        self.assertEqual(combine("same", [row("b", "bound", [37])])["status"], "BOUNDED")

    def test_witnesses_are_not_exhaustive(self):
        r = combine("same", [row("a", "witness", [37]), row("b", "witness", [53])])
        self.assertEqual(r["status"], "OBSERVED")
        self.assertIsNone(r["bound"])

    def test_scope_mismatch(self):
        with self.assertRaises(ValueError):
            combine("same", [row("x", "witness", [37], scope="other")])

    def test_same_id_conflicting_payload(self):
        with self.assertRaises(ValueError):
            combine("same", [row("x", "candidate", [37]), row("x", "candidate", [53])])

    def test_unknown_cannot_assert_values(self):
        with self.assertRaises(ValueError):
            combine("same", [row("x", "unknown", [37])])

    def test_order_and_duplicate_invariance(self):
        rows = [
            row("a", "bound", [1, 2]),
            row("b", "bound", [2, 3]),
            row("w", "witness", [2]),
            row("u", "unknown", reason="truncated"),
        ]
        want = combine("same", rows)
        for perm in itertools.permutations(rows):
            self.assertEqual(combine("same", list(perm) + [perm[0]]), want)
        self.assertEqual(want["bound"], [2])
        self.assertEqual(want["status"], "OBSERVED_BOUNDED")

    def test_exhaustive_sound_bounds(self):
        universe = set(range(3))
        sets = [{x for x in universe if mask >> x & 1} for mask in range(8)]
        for actual, a, b, w in itertools.product(sets, repeat=4):
            if actual <= a and actual <= b and w <= actual:
                rows = [row("a", "bound", sorted(a)), row("b", "bound", sorted(b))]
                if w:
                    rows.append(row("w", "witness", sorted(w)))
                r = combine("same", rows)
                self.assertEqual(set(r["bound"]), a & b)
                self.assertTrue(actual <= set(r["bound"]))
                self.assertNotEqual(r["status"], "CONFLICT")

    def test_empty_evidence(self):
        self.assertEqual(combine("same", [])["status"], "UNKNOWN")

    def test_invalid_inputs(self):
        for bad in (None, "", 42):
            with self.subTest(scope=bad), self.assertRaises(ValueError):
                combine(bad, [])
        for bad in (
            row("", "candidate", [1]),
            row("x", "candidate", [1], family=""),
            row("x", "bogus", [1]),
            row("x", "unknown"),
            row("x", "candidate", []),
            row("x", "witness", []),
            row("x", "candidate", [True]),
            row("x", "candidate", [-1]),
            row("x", "candidate", ["1"]),
            row("x", "candidate", [1], reason=1),
            {**row("x", "candidate", [1]), "extra": 1},
            {**row("x", "candidate", [1]), "values": "1"},
            {**row("x", "candidate", [1]), "kind": []},
        ):
            with self.subTest(row=bad), self.assertRaises(ValueError):
                combine("same", [bad])

    def test_outside_bound_candidate_is_not_conflict(self):
        result = combine("same", [row("c", "candidate", [1, 2]), row("b", "bound", [1])])
        self.assertEqual(result["candidate_outside_bound"], [2])
        self.assertEqual(result["status"], "BOUNDED")
        self.assertEqual(result["sources"], ["b", "c"])

    def test_provenance(self):
        first = row("x", "candidate", [3, 1, 1], family="raw")
        second = row("u", "unknown", family="high", reason="missing")
        result = combine("same", [first, second])
        self.assertEqual(result["families"], ["high", "raw"])
        self.assertEqual(result["evidence"][1]["values"], [1, 3])
        self.assertEqual(result["evidence"][0]["reason"], "missing")
        self.assertEqual(first["values"], [3, 1, 1])

    def test_error_reasons_are_stable(self):
        cases = [
            ("same", [row("a", "candidate", [1], scope="other")], "schema or scope mismatch"),
            ("same", [row("", "candidate", [1])], "identity"),
            ("same", [row("a", "bogus", [1])], "kind"),
            ("same", [row("a", "candidate", [-1])], "values"),
            ("same", [row("a", "candidate", [1], reason=1)], "reason"),
            ("same", [row("a", "unknown", [1])], "unknown payload"),
            ("same", [row("a", "candidate", [])], "empty claim"),
            ("", [], "scope"),
            ("same", [row("a", "candidate", [1]), row("a", "candidate", [2])], "identity collision"),
        ]
        for scope, rows, reason in cases:
            with self.subTest(reason=reason), self.assertRaises(ValueError) as caught:
                combine(scope, rows)
            self.assertEqual(str(caught.exception), reason)

    def test_witness_union_and_scope_provenance(self):
        result = combine("same", [row("a", "witness", [37]), row("b", "witness", [53])])
        self.assertEqual(result["witnesses"], [37, 53])
        self.assertEqual([item["scope"] for item in result["evidence"]], ["same", "same"])
