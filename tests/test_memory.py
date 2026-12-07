import unittest

from theseus_semantic_evidence.access import AddressSpaceSpec
from theseus_semantic_evidence.memory import ByteMemory

RAM = AddressSpaceSpec(3, 1)
SPACES = {"ram": RAM, "other": RAM, "word": AddressSpaceSpec(2, 2)}


class MemoryTests(unittest.TestCase):
    def memory(self, endian="little"):
        return ByteMemory("fixture", endian, SPACES, {})

    def test_overlap_unknown_and_snapshot(self):
        original = self.memory().write("ram", 0, (0x10, 0x20, 0x30, 0x40))
        changed = original.write("ram", 1, (0xAA, None))
        self.assertEqual(changed.read("ram", 0, 4), (0x10, 0xAA, None, 0x40))
        self.assertEqual(original.read("ram", 0, 4), (0x10, 0x20, 0x30, 0x40))
        self.assertEqual(changed.read("other", 0, 4), (None,) * 4)
        self.assertEqual(
            changed.write("ram", 2, (0xBB,)).read("ram", 0, 4), (0x10, 0xAA, 0xBB, 0x40)
        )
        self.assertEqual(original.write("ram", 2, (0xBB,)).write("ram", 1, (0xAA, None)), changed)
        self.assertEqual(self.memory().write("ram", 0, (None,)), self.memory())

    def test_endian_and_unknown(self):
        for endian, expected in (("little", (0x34, 0x12)), ("big", (0x12, 0x34))):
            m = self.memory(endian).write_int("word", 5, 2, 0x1234)
            self.assertEqual(m.read("word", 5, 2), expected)
            self.assertEqual(m.read_int("word", 5, 2), 0x1234)
            self.assertIsNone(m.write("word", 6, (None,)).read_int("word", 5, 2))
            self.assertEqual(m.write_int("word", 5, 2, 0).read_int("word", 5, 2), 0)
            self.assertEqual(m.write_int("word", 5, 2, 65535).read_int("word", 5, 2), 65535)
            self.assertEqual(m.write_int("word", 5, 2, None).read("word", 5, 2), (None, None))

    def test_alias_join(self):
        m = self.memory()
        result = m.may_write((("ram", 0), ("ram", 1)), (1, 1))
        self.assertEqual(result.read("ram", 0, 3), (None, 1, None))
        self.assertEqual(m.read("ram", 0, 3), (None, None, None))
        self.assertEqual(m.may_write((("ram", 0),), (1, 1)), m.write("ram", 0, (1, 1)))
        self.assertEqual(m.may_write((("ram", 0), ("ram", 0)), (1,)), m.write("ram", 0, (1,)))
        self.assertEqual(m.may_write((("ram", 0), ("other", 0)), (1,)), m)
        known = m.write("ram", 0, (0, 1, 0))
        self.assertEqual(
            known.may_write((("ram", 0), ("ram", 2)), (1,)).read("ram", 0, 3), (None, 1, None)
        )
        self.assertEqual(known.join(known), known)
        self.assertEqual(known.join(m), m)
        self.assertEqual(m.join(known), m)

    def test_scope_and_geometry(self):
        m = self.memory()
        for other in (
            ByteMemory("different", "little", SPACES, {}),
            self.memory("big"),
            ByteMemory("fixture", "little", {"ram": RAM}, {}),
        ):
            with self.assertRaisesRegex(ValueError, "^scope mismatch$"):
                m.join(other)
        for space, address, width in (
            ("missing", 0, 1),
            ("ram", -1, 1),
            ("ram", 7, 2),
            ("ram", 0, 0),
            ("ram", True, 1),
            ("ram", 0, True),
        ):
            with self.assertRaisesRegex(ValueError, "^address range$"):
                m.read(space, address, width)
        self.assertEqual(m.write("word", 7, (255,)).read("word", 7, 1), (255,))
        for payload in ((), (256,), (-1,), (True,), (1.0,)):
            with self.assertRaises(ValueError):
                m.write("ram", 0, payload)
        with self.assertRaisesRegex(ValueError, "^empty targets$"):
            m.may_write((), (1,))
        with self.assertRaises(ValueError):
            m.may_write((("ram", 0), ("ram", 8)), (1,))
        for value in (-1, 256, True, 1.0):
            with self.assertRaisesRegex(ValueError, "^integer value$"):
                m.write_int("ram", 0, 1, value)
        with self.assertRaises(ValueError):
            m.write_int("ram", 7, 2, None)

    def test_constructor_copies_and_validates(self):
        spaces = dict(SPACES)
        known = {("ram", 0): 0}
        m = ByteMemory("fixture", "little", spaces, known)
        spaces.clear()
        known.clear()
        self.assertEqual(m.read("ram", 0, 1), (0,))
        with self.assertRaises(TypeError):
            m.known[("ram", 0)] = 1
        with self.assertRaises(TypeError):
            m.spaces["ram"] = RAM
        for scope, endian, geometry, cells, error in (
            ("", "little", SPACES, {}, "scope"),
            (True, "little", SPACES, {}, "scope"),
            ("fixture", "middle", SPACES, {}, "endian"),
            ("fixture", "little", {"": RAM}, {}, "geometry"),
            ("fixture", "little", {"ram": 8}, {}, "geometry"),
            ("fixture", "little", SPACES, {("missing", 0): 0}, "address range"),
            ("fixture", "little", SPACES, {("ram", 8): 0}, "address range"),
            ("fixture", "little", SPACES, {("ram", 0): None}, "byte"),
            ("fixture", "little", SPACES, {("ram", 0): 256}, "byte"),
        ):
            with self.assertRaisesRegex(ValueError, f"^{error}$"):
                ByteMemory(scope, endian, geometry, cells)
