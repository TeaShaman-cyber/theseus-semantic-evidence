import unittest

from scripts.codex_review_changed_files import extract_changed_paths
from scripts.review_gate_required import classify_paths, parse_paths
from scripts.write_mutation_receipt import classify


class QaContractTests(unittest.TestCase):
    def test_risk_boundary(self):
        for path in (
            "src/a.py",
            "tests/a.py",
            "qa/crap/report.py",
            ".github/workflows/review-gate.yml",
            "requirements/ci-heavy.txt",
            ".coderabbit.yaml",
            "docs/qa.md",
        ):
            with self.subTest(path=path):
                self.assertTrue(classify_paths([path])["required"])
        self.assertFalse(classify_paths(["README.md"])["required"])

    def test_rename_checks_both_paths_and_rejects_truncation(self):
        files = [{"filename": "docs/old.md", "previous_filename": "src/a.py", "status": "renamed"}]
        self.assertTrue(classify_paths(extract_changed_paths(files, expected_count=1))["required"])
        with self.assertRaises(ValueError):
            extract_changed_paths(files, expected_count=2)
        self.assertEqual(parse_paths(b"a\0b\0", nul_delimited=True), ["a", "b"])

    def test_mutation_receipt(self):
        counts = {
            "killed": 2,
            "survived": 0,
            "total": 2,
            "no_tests": 0,
            "skipped": 0,
            "suspicious": 0,
            "timeout": 0,
            "check_was_interrupted_by_user": 0,
            "segfault": 0,
        }
        self.assertEqual(classify(counts)[0], "MUTATION_CLEAN")
        self.assertEqual(classify({**counts, "killed": 1, "survived": 1})[0], "SURVIVORS_PRESENT")
        self.assertEqual(classify({**counts, "killed": 1, "timeout": 1})[0], "MUTATION_INCOMPLETE")
        self.assertEqual(classify({**counts, "total": 3})[0], "MUTATION_RUNTIME_FAILED")
        self.assertEqual(classify({**counts, "killed": True})[0], "MUTATION_RUNTIME_FAILED")
