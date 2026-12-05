"""Contract tests on archived synthetic Ghidra captures."""

import copy
import hashlib
import json
import unittest
from pathlib import Path

from theseus_semantic_evidence.cfg import verify_capture

FIXTURES = Path(__file__).parent / "fixtures/cfg"
MANIFEST = json.loads((FIXTURES / "manifest.json").read_text())


def load(name="loop"):
    filename = name + ".bin.packet.json"
    raw = (FIXTURES / filename).read_bytes()
    record = MANIFEST["packets"][filename]
    return raw, record


class CaptureTests(unittest.TestCase):
    def test_exact_capture_preserved(self):
        for name in ("join", "loop", "swap", "swap_mov"):
            raw, record = load(name)
            with self.subTest(name=name):
                self.assertEqual(verify_capture(raw, record), json.loads(raw))

    def test_wrong_digest_and_recapture(self):
        raw, record = load()
        for other in (
            raw + b" ",
            load("join")[0],
            (FIXTURES / "recapture/loop.bin.packet.json").read_bytes(),
        ):
            with (
                self.subTest(digest=hashlib.sha256(other).hexdigest()),
                self.assertRaisesRegex(ValueError, "^capture digest$"),
            ):
                verify_capture(other, record)

    def reject(self, change, reason):
        raw, record = load()
        packet = json.loads(raw)
        change(packet)
        payload = json.dumps(packet).encode()
        with self.assertRaisesRegex(ValueError, "^" + reason + "$"):
            verify_capture(payload, {**record, "sha256": hashlib.sha256(payload).hexdigest()})

    def test_identity(self):
        for key in ("capture", "target_sha256", "language", "compiler", "procedure"):
            with self.subTest(key=key):
                self.reject(lambda p, key=key: p.update({key: "wrong"}), "capture identity")

    def test_schema_and_coverage(self):
        self.reject(lambda p: p.update(schema="other"), "capture schema")
        self.reject(lambda p: p.update(coverage="truncated"), "capture coverage")

    def test_duplicate_block_and_operation(self):
        self.reject(lambda p: p["blocks"].append(copy.deepcopy(p["blocks"][0])), "block identity")
        self.reject(
            lambda p: p["blocks"][0]["ops"].append(copy.deepcopy(p["blocks"][0]["ops"][0])),
            "operation identity",
        )

    def test_edge_slots_and_polarity(self):
        self.reject(lambda p: p["blocks"][1]["edges"][0].update(out=3), "out slots")
        self.reject(lambda p: p["blocks"][1]["edges"][0].update(dst=99), "edge destination")
        self.reject(lambda p: p["blocks"][1]["edges"][0].update({"in": 3}), "in slots")
        self.reject(lambda p: p["blocks"][1]["ops"][-1].update(true=99), "guard edges")
        self.reject(
            lambda p: p["blocks"][1]["ops"][-1].update(false=p["blocks"][1]["ops"][-1]["true"]),
            "guard edges",
        )

    def test_phi_and_definition(self):
        self.reject(lambda p: p["blocks"][1]["ops"][0]["preds"][0].update(pred=2), "phi edges")
        self.reject(
            lambda p: p["blocks"][1]["ops"][0]["inputs"][1].update({"def": "missing"}),
            "definition mismatch",
        )
        self.reject(
            lambda p: p["blocks"][1]["ops"][0]["output"].update({"def": "missing"}),
            "output definition",
        )
        self.reject(lambda p: p["blocks"][1]["ops"][0]["inputs"][1].update(size=0), "operand type")

    def test_unresolved_value_and_order_retained(self):
        raw, record = load("swap")
        p = verify_capture(raw, record)
        self.assertTrue(
            any(
                v["space"] == "unique" and "def" not in v and "param" not in v
                for b in p["blocks"]
                for o in b["ops"]
                for v in o["inputs"]
            )
        )
        self.assertEqual(p["blocks"], json.loads(raw)["blocks"])

    def test_strict_numeric_slots(self):
        self.reject(lambda p: p["blocks"][0].update(id=False), "block identity")
        self.reject(lambda p: p["blocks"][0]["edges"][0].update(out=False), "out slots")
        self.reject(lambda p: p["blocks"][0]["edges"][0].update(dst=True), "edge destination")
        self.reject(lambda p: p["blocks"][0]["edges"][0].update({"in": -1}), "edge destination")
        self.reject(lambda p: p["blocks"][1]["ops"][0]["preds"][0].update(pred=False), "phi edges")
        self.reject(lambda p: p["blocks"][1]["ops"][-1].update(true=2.0), "guard edges")

    def test_invalid_operation_metadata(self):
        self.reject(lambda p: p["blocks"][0]["ops"][0].update(id=""), "operation identity")
        self.reject(lambda p: p["blocks"][0]["ops"][0].update(code=""), "operation type")
        self.reject(lambda p: p["blocks"][0]["ops"][0].update(dead=0), "operation type")
        self.reject(
            lambda p: p["blocks"][0]["ops"][0]["inputs"][0].update(space=""), "operand type"
        )
        self.reject(
            lambda p: p["blocks"][0]["ops"][0]["inputs"][0].update(offset="nothex"),
            "operand offset",
        )
        self.reject(
            lambda p: p["blocks"][0]["ops"][0]["inputs"][0].update(param=-1), "parameter ordinal"
        )
        self.reject(lambda p: p["blocks"][0]["ops"][0]["inputs"][0].update(size=9), "operand type")

    def test_phi_and_terminator_order(self):
        self.reject(
            lambda p: p["blocks"][1]["ops"].insert(0, p["blocks"][1]["ops"].pop(-2)), "phi order"
        )
        self.reject(lambda p: p["blocks"][1]["ops"][-1]["inputs"].pop(), "guard position")
        self.reject(
            lambda p: p["blocks"][1]["ops"].insert(-2, p["blocks"][1]["ops"].pop()),
            "unsupported multiway",
        )
        self.reject(lambda p: p["blocks"][-1]["ops"].reverse(), "return edges")

    def test_malformed_structure(self):
        self.reject(lambda p: p.update(blocks={}), "malformed capture")
        self.reject(lambda p: p["blocks"][0].update(edges={}), "malformed capture")
        self.reject(lambda p: p["blocks"][0]["ops"][0].update(inputs={}), "malformed capture")
        self.reject(lambda p: p["blocks"][0]["ops"][0].pop("id"), "malformed capture")

    def test_invalid_target_digest_even_when_expected(self):
        raw, record = load()
        packet = json.loads(raw)
        packet["target_sha256"] = "x" * 64
        payload = json.dumps(packet).encode()
        with self.assertRaisesRegex(ValueError, "^target digest$"):
            verify_capture(
                payload,
                {
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "identity": {**record["identity"], "target_sha256": packet["target_sha256"]},
                },
            )

    def test_incomplete_block_and_edge_shapes(self):
        self.reject(lambda p: p.update(blocks=[]), "block identity")
        self.reject(lambda p: p["blocks"][0].update(id=9), "block identity")
        self.reject(lambda p: p["blocks"][0].update(ops={}), "malformed capture")
        self.reject(lambda p: p["blocks"][1]["ops"][0].update(preds={}), "malformed capture")
        self.reject(lambda p: p["blocks"][1].update(ops=[]), "unsupported multiway")
        self.reject(lambda p: p["blocks"][1]["ops"][0]["inputs"].pop(), "phi edges")

    def test_definition_storage_mismatch(self):
        self.reject(
            lambda p: p["blocks"][1]["ops"][0]["inputs"][1].update(offset="ffffffff"),
            "definition mismatch",
        )
        self.reject(
            lambda p: p["blocks"][1]["ops"][0]["inputs"][1].update(space="other"),
            "definition mismatch",
        )
        self.reject(
            lambda p: p["blocks"][1]["ops"][0]["inputs"][1].update(size=1), "definition mismatch"
        )

    def test_missing_identity_and_malformed_json(self):
        raw, record = load()
        for identity in ({}, {**record["identity"], "capture": ""}):
            with self.assertRaisesRegex(ValueError, "^capture identity$"):
                verify_capture(raw, {**record, "identity": identity})
        for payload in (b"[]", b"null", b"{}", b"{broken"):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                verify_capture(payload, {**record, "sha256": hashlib.sha256(payload).hexdigest()})

    def test_invalid_branch_placement(self):
        def change(p):
            ops = p["blocks"][1]["ops"]
            extra = copy.deepcopy(ops[-1])
            extra["id"] = "extra-branch"
            ops.insert(-1, extra)

        self.reject(change, "guard position")

    def test_duplicate_destination_is_not_a_two_way_guard(self):
        def change(p):
            edges = p["blocks"][1]["edges"]
            edges[1].update(dst=edges[0]["dst"], **{"in": 1})

        self.reject(change, "guard edges")

    def test_unconditional_branch_must_terminate_block(self):
        raw, record = load("join")
        packet = json.loads(raw)
        ops = packet["blocks"][1]["ops"]
        self.assertEqual(ops[-1]["code"], "BRANCH")
        ops.insert(0, ops.pop())
        changed = json.dumps(packet).encode()
        with self.assertRaisesRegex(ValueError, "^branch position$"):
            verify_capture(changed, {**record, "sha256": hashlib.sha256(changed).hexdigest()})

    def test_equivalent_storage_offset_spellings(self):
        raw, record = load()
        packet = json.loads(raw)
        use = packet["blocks"][1]["ops"][0]["inputs"][1]
        self.assertIn("def", use)
        use["offset"] = "0" + use["offset"]
        changed = json.dumps(packet).encode()
        self.assertEqual(
            verify_capture(changed, {**record, "sha256": hashlib.sha256(changed).hexdigest()}),
            packet,
        )
