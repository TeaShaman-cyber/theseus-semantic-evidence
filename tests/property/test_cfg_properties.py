"""Integrity mutation tests on a real archived synthetic capture."""

import hashlib
import json
import unittest
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from theseus_semantic_evidence.cfg import verify_capture

FIXTURES = Path(__file__).parents[1] / "fixtures/cfg"
RAW = (FIXTURES / "loop.bin.packet.json").read_bytes()
RECORD = json.loads((FIXTURES / "manifest.json").read_text())["packets"]["loop.bin.packet.json"]


class CaptureProperties(unittest.TestCase):
    @settings(max_examples=200, deadline=None, derandomize=True)
    @given(
        st.integers(min_value=0, max_value=len(RAW) - 1), st.integers(min_value=1, max_value=255)
    )
    def test_changed_byte_rejected(self, index, mask):
        changed = RAW[:index] + bytes([RAW[index] ^ mask]) + RAW[index + 1 :]
        with self.assertRaisesRegex(ValueError, "^capture digest$"):
            verify_capture(changed, RECORD)

    @settings(max_examples=200, deadline=None, derandomize=True)
    @given(st.integers(min_value=2, max_value=2**32 - 1))
    def test_outgoing_slot_gap_rejected_even_with_new_digest(self, slot):
        packet = json.loads(RAW)
        packet["blocks"][0]["edges"][0]["out"] = slot
        raw = json.dumps(packet).encode()
        with self.assertRaisesRegex(ValueError, "^out slots$"):
            verify_capture(raw, {**RECORD, "sha256": hashlib.sha256(raw).hexdigest()})
