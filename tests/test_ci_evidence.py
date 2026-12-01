import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import ci_evidence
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

    def test_partial_required_suite_does_not_pass(self):
        class Incomplete(unittest.TestCase):
            def test_success(self):
                pass

            @unittest.skip("Synthetic skip")
            def test_skip(self):
                pass

            @unittest.expectedFailure
            def test_expected_failure(self):
                self.fail("Synthetic expected failure")

        runner = unittest.TextTestRunner(stream=io.StringIO(), resultclass=EvidenceResult)
        for name, count in (("test_skip", "skipped_events"), ("test_expected_failure", "expected_failures")):
            with self.subTest(case=name):
                summary = summarize(runner.run(unittest.TestSuite([Incomplete("test_success"), Incomplete(name)])))
                self.assertEqual((summary["started"], summary["passed"], summary[count], summary["result"]),
                                 (2, 1, 1, "unknown"))

    def test_skipped_class_does_not_disappear_from_required_evidence(self):
        class SkippedClass(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                raise unittest.SkipTest("Synthetic class setup skip")

            def test_requires_setup(self):
                pass

        suite = unittest.TestSuite([unittest.FunctionTestCase(lambda: None), SkippedClass("test_requires_setup")])
        runner = unittest.TextTestRunner(stream=io.StringIO(), resultclass=EvidenceResult)
        summary = summarize(runner.run(suite))
        self.assertEqual(summary["started"], summary["passed"])
        self.assertEqual(summary["skipped_events"], 1)
        self.assertEqual(summary["result"], "unknown")

    def test_cli_exports_incomplete_evidence_and_fails_required_check(self):
        def skipped():
            raise unittest.SkipTest("Synthetic missing coverage")

        suite = unittest.TestSuite([unittest.FunctionTestCase(lambda: None), unittest.FunctionTestCase(skipped)])
        revision = "a" * 40
        with TemporaryDirectory() as work:
            output = Path(work) / "evidence"
            args = ["ci_evidence", "--expected-revision", revision, "--output-dir", str(output)]
            with (
                patch("sys.argv", args),
                patch.dict("os.environ", {}, clear=True),
                patch.object(ci_evidence, "check_revision"),
                patch.object(ci_evidence.check_standards, "measure", return_value=([True] * 9, [])),
                patch.object(unittest.TestLoader, "discover", return_value=suite),
            ):
                self.assertEqual(ci_evidence.main(), 1)
            unit = json.loads((output / "unit-tests.json").read_text())
            report = json.loads((output / "standards.json").read_text())
            self.assertEqual(unit["result"], "unknown")
            tests, = [item for item in report["observations"] if item["standard_id"] == "tests"]
            self.assertEqual((tests["execution"], tests["result"]), ("executed", "unknown"))
            self.assertTrue(any("1 skip event(s)" in note for note in tests["limitations"]))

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
