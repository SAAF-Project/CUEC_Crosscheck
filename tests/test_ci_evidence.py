import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.ci_evidence import EvidenceResult, test_summary as summarize, write_evidence


class CIEvidenceTests(unittest.TestCase):
    def run_case(self, behavior):
        test = unittest.FunctionTestCase(behavior)
        runner = unittest.TextTestRunner(stream=io.StringIO(), resultclass=EvidenceResult)
        return summarize(runner.run(unittest.TestSuite([test])))

    def test_native_success_count(self):
        summary = self.run_case(lambda: None)
        self.assertEqual((summary["started"], summary["passed"], summary["result"]), (1, 1, "pass"))

    def test_native_failure_is_retained(self):
        def fail():
            self.fail("Synthetic test failure")

        summary = self.run_case(fail)
        self.assertEqual((summary["started"], summary["failures"], summary["result"]), (1, 1, "fail"))

    def test_all_skipped_is_unknown(self):
        def skip():
            raise unittest.SkipTest("Synthetic skipped test")

        summary = self.run_case(skip)
        self.assertEqual((summary["started"], summary["skipped_events"], summary["result"]), (1, 1, "unknown"))

    def test_empty_suite_is_unknown(self):
        runner = unittest.TextTestRunner(stream=io.StringIO(), resultclass=EvidenceResult)
        summary = summarize(runner.run(unittest.TestSuite()))
        self.assertEqual((summary["started"], summary["passed"], summary["result"]), (0, 0, "unknown"))

    def test_partial_pair_does_not_become_visible(self):
        with TemporaryDirectory() as work:
            output = Path(work) / "evidence"
            with patch.object(Path, "write_text", side_effect=OSError("Synthetic write failure")):
                with self.assertRaises(OSError):
                    write_evidence(output, b"{}", {})
            self.assertFalse(output.exists())
            self.assertEqual(list(Path(work).iterdir()), [])

    def test_existing_evidence_is_never_reused_or_replaced(self):
        with TemporaryDirectory() as work:
            output = Path(work) / "evidence"
            write_evidence(output, b'{"value":1}', {"value": 1})
            with self.assertRaises(FileExistsError):
                write_evidence(output, b'{"value":2}', {"value": 2})
            self.assertEqual((output / "unit-tests.json").read_bytes(), b'{"value":1}')
