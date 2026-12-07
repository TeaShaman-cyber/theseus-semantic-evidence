import unittest

from theseus_semantic_evidence.access import AddressSpaceSpec, merge

SCOPE = "fixture/capture/profile/pc/context/seed/projection"
A = ["ram", "READ", 8196, 4]
B = ["ram", "READ", 8200, 4]


def row(identity, kind, values, scope=SCOPE, family="SLEIGH", reason=None):
    return {
        "id": identity,
        "scope": scope,
        "kind": kind,
        "values": values,
        "family": family,
        "reason": reason,
    }


class AccessTests(unittest.TestCase):
    def test_match_and_original_sequence(self):
        rows = [row("a", "candidate", [B, A]), row("b", "witness", [A, B, A])]
        r = merge(SCOPE, iter(rows))
        self.assertEqual(r["witnesses"], [tuple(A), tuple(B)])
        self.assertEqual(r["candidates"], r["witnesses"])
        self.assertEqual(r["status"], "OBSERVED")
        self.assertIsNone(r["bound"])
        self.assertEqual(r["sources"], ["a", "b"])
        self.assertEqual(r["families"], ["SLEIGH"])
        self.assertEqual(r["unknowns"], [])
        self.assertEqual(r["input_occurrences"], {"a": 2, "b": 3})
        self.assertEqual(
            r["source_values"], {"a": [tuple(B), tuple(A)], "b": [tuple(A), tuple(B), tuple(A)]}
        )
        self.assertEqual(
            r["evidence"],
            [
                {**rows[0], "values": [tuple(A), tuple(B)]},
                {**rows[1], "values": [tuple(A), tuple(B)]},
            ],
        )
        self.assertEqual(r, merge(SCOPE, list(reversed(rows)) + rows))

    def test_distinct_width_kind_space(self):
        variants = [A, ["ram", "READ", 8196, 2], ["ram", "WRITE", 8196, 4], ["io", "READ", 8196, 4]]
        self.assertEqual(
            merge(SCOPE, [row("a", "candidate", variants)])["candidates"],
            sorted(map(tuple, variants)),
        )

    def test_context_mismatch(self):
        with self.assertRaisesRegex(ValueError, "^schema or scope mismatch$"):
            merge(SCOPE, [row("a", "candidate", [A], scope="other")])

    def test_unknown_not_empty(self):
        r = merge(SCOPE, [row("a", "unknown", [], reason="TRUNCATED"), row("b", "witness", [A])])
        self.assertEqual(r["witnesses"], [tuple(A)])
        self.assertIsNone(r["bound"])
        self.assertEqual(r["unknowns"], ["a"])
        self.assertEqual(r["source_values"]["a"], [])
        self.assertEqual(r["evidence"][0]["reason"], "TRUNCATED")

    def test_conflict_and_outside_candidate(self):
        narrow = ["ram", "READ", 8196, 2]
        r = merge(
            SCOPE,
            [row("a", "bound", [narrow]), row("b", "witness", [A]), row("c", "candidate", [B])],
        )
        self.assertEqual(r["status"], "CONFLICT")
        self.assertEqual(r["bound"], [tuple(narrow)])
        self.assertEqual(r["candidate_outside_bound"], [tuple(B)])

    def test_empty_bound_and_empty_input(self):
        r = merge(SCOPE, [row("a", "bound", [])])
        self.assertEqual(r["bound"], [])
        self.assertEqual(r["status"], "BOUND_EMPTY")
        self.assertEqual(merge(SCOPE, [])["status"], "UNKNOWN")

    def test_invalid_access(self):
        for value in (
            None,
            [],
            ["ram", "READ", 1],
            [*A, 0],
            ["", "READ", 1, 1],
            [0, "READ", 1, 1],
            ["ram", "EXEC", 1, 1],
            ["ram", [], 1, 1],
            ["ram", "READ", True, 1],
            ["ram", "READ", -1, 1],
            ["ram", "READ", 2**64, 1],
            ["ram", "READ", 0.0, 1],
            ["ram", "READ", 1, False],
            ["ram", "READ", 1, 0],
            ["ram", "READ", 1, -1],
            ["ram", "READ", 2**64 - 1, 2],
            ["ram", "READ", 1, 1.0],
        ):
            with (
                self.subTest(value=value),
                self.assertRaisesRegex(ValueError, "^access (shape|fields)$"),
            ):
                merge(SCOPE, [row("a", "candidate", [value])])

    def test_byte_range_boundary(self):
        values = [["ram", "READ", 0, 1], ["ram", "READ", 2**64 - 1, 1], ["ram", "WRITE", 0, 2**64]]
        self.assertEqual(
            merge(SCOPE, [row("a", "candidate", values)])["candidates"], sorted(map(tuple, values))
        )

    def test_same_id_sequence_collision(self):
        for second in ([B, A], [A], [A, B, A]):
            with (
                self.subTest(second=second),
                self.assertRaisesRegex(ValueError, "^source sequence collision$"),
            ):
                merge(SCOPE, [row("a", "witness", [A, B]), row("a", "witness", second)])

    def test_invalid_rows_and_metadata(self):
        for bad in (
            row("", "candidate", [A]),
            row([], "candidate", [A]),
            row("a", "candidate", None),
            row("a", "unknown", [A], reason="missing"),
            row("a", "candidate", []),
            row("a", "candidate", [A], family=""),
            {**row("a", "candidate", [A]), "extra": 1},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                merge(SCOPE, [bad])
        with self.assertRaisesRegex(ValueError, "^identity collision$"):
            merge(SCOPE, [row("a", "candidate", [A]), row("a", "witness", [A])])
        with self.assertRaisesRegex(ValueError, "^scope$"):
            merge("", [])

    def test_output_does_not_alias_input(self):
        event = list(A)
        result = merge(SCOPE, [row("a", "witness", [event])])
        event[2] = 0
        self.assertEqual(result["source_values"]["a"], [tuple(A)])

    def test_reused_iterator_row_is_snapshotted(self):
        item = row("a", "candidate", [A])

        def rows():
            yield item
            item.update(id="b", kind="witness", values=[B])
            yield item

        r = merge(SCOPE, rows())
        self.assertEqual(r["candidates"], [tuple(A)])
        self.assertEqual(r["witnesses"], [tuple(B)])
        self.assertEqual(r["sources"], ["a", "b"])

    def test_schema_error_reasons(self):
        for bad, reason in (
            (row(1, "candidate", [A]), "identity"),
            (row("a", "candidate", None), "values"),
            (row("", "candidate", [A]), "identity"),
        ):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "^" + reason + "$"):
                merge(SCOPE, [bad])


class AddressGeometryTests(unittest.TestCase):
    def test_cp1600_normalizes_before_range_check(self):
        spec = AddressSpaceSpec(16, 2)
        self.assertEqual(spec.capacity, 131072)
        self.assertEqual(spec.normalize(0x10, 2, 2), 0x20)
        self.assertEqual(spec.normalize(0xFFFE, 4, 2), 0x1FFFC)
        self.assertEqual(spec.normalize(0xFFFF, 2, 2), 0x1FFFE)
        with self.assertRaisesRegex(ValueError, "^address range$"):
            spec.normalize(0xFFFF, 4, 2)

    def test_byte_geometry_and_nonstandard_units(self):
        self.assertEqual(AddressSpaceSpec(1, 1).normalize(1, 1, 1), 1)
        byte_space = AddressSpaceSpec(64, 1)
        self.assertEqual(byte_space.normalize(2**64 - 1, 1, 8), 2**64 - 1)
        self.assertEqual(byte_space.normalize(0, 2**64, 8), 0)
        three = AddressSpaceSpec(9, 3)
        self.assertEqual(three.capacity, 1536)
        self.assertEqual(three.normalize(511, 3, 2), 1533)
        self.assertEqual(three.normalize(0, 1536, 2), 0)

    def test_invalid_geometry(self):
        for bits, unit in (
            (0, 1),
            (-1, 1),
            (65, 1),
            (64, 2),
            (1, 0),
            (1, -1),
            (True, 1),
            (1, True),
            (1.0, 1),
            (1, 1.0),
        ):
            with (
                self.subTest(bits=bits, unit=unit),
                self.assertRaisesRegex(ValueError, "^geometry$"),
            ):
                AddressSpaceSpec(bits, unit)

    def test_invalid_pointer_and_range(self):
        spec = AddressSpaceSpec(9, 2)
        for raw, width, pointer in (
            (-1, 1, 2),
            (512, 1, 2),
            (0, 0, 2),
            (0, -1, 2),
            (0, 1025, 2),
            (True, 1, 2),
            (0.0, 1, 2),
            (0, True, 2),
            (0, 1.0, 2),
        ):
            with (
                self.subTest(raw=raw, width=width),
                self.assertRaisesRegex(ValueError, "^address range$"),
            ):
                spec.normalize(raw, width, pointer)
        for pointer in (0, 1, 3, 2.0, True):
            with (
                self.subTest(pointer=pointer),
                self.assertRaisesRegex(ValueError, "^pointer width$"),
            ):
                spec.normalize(0, 1, pointer)

    def test_byte_range_does_not_scale_again(self):
        spec = AddressSpaceSpec(16, 2)
        self.assertTrue(spec.contains_byte_range(0x1FFFF, 1))
        self.assertFalse(spec.contains_byte_range(0x1FFFF, 2))
        self.assertFalse(spec.contains_byte_range(0x20000, 1))
        self.assertFalse(spec.contains_byte_range(-1, 1))
        self.assertFalse(spec.contains_byte_range(0, 0))
        self.assertFalse(spec.contains_byte_range(True, 1))
        self.assertFalse(spec.contains_byte_range(0, True))
