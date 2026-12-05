"""Regression replay of archived synthetic observations, not a fresh provider run."""

import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path

from theseus_semantic_evidence.access import merge


class AccessReplayTests(unittest.TestCase):
    def test_archived_projection_parity(self):
        data = (Path(__file__).parent / "fixtures/access/replay.jsonl").read_bytes()
        self.assertEqual(
            hashlib.sha256(data).hexdigest(),
            "955c5e3d689f8218ad527157557a89fd5378c731f521b09122b72a7781b0862a",
        )
        counts = Counter()
        for line in data.splitlines():
            case = json.loads(line)
            expected = case["result"]
            with self.subTest(case=case["case"], variant=case.get("variant")):
                if expected is None:
                    self.assertEqual(case["status"], "NO_EVENTS_IN_THIS_RUN")
                    self.assertEqual((case["high_count"], case["raw_count"]), (0, 0))
                    counts[case["status"]] += 1
                    continue
                rows = expected["evidence"]
                scope = json.dumps(
                    rows[0]["scope"], sort_keys=True, separators=(",", ":"), allow_nan=False
                )
                inputs = [
                    {
                        **row,
                        "scope": json.dumps(
                            row["scope"], sort_keys=True, separators=(",", ":"), allow_nan=False
                        ),
                        "values": expected["source_values"][row["id"]],
                    }
                    for row in rows
                ]
                actual = json.loads(json.dumps(merge(scope, inputs)))
                expected["evidence"] = [
                    {
                        **row,
                        "scope": json.dumps(
                            row["scope"], sort_keys=True, separators=(",", ":"), allow_nan=False
                        ),
                    }
                    for row in rows
                ]
                self.assertEqual(actual, expected)
                counts[actual["status"]] += 1
        self.assertEqual(counts, {"OBSERVED": 18, "UNKNOWN": 3, "NO_EVENTS_IN_THIS_RUN": 1})
