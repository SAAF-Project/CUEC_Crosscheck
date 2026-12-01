"""Export standards observations and the native unittest result for one clean revision.

The evidence envelope follows agent-template (MIT), revision
9dbe62452ac5838b150744857eb83b81c06c1063, schemas/evidence-v1.schema.json.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unittest

from scripts import check_standards


ROOT = check_standards.ROOT.resolve()
STANDARD_IDS = ("readme", "agent", "criteria", "security", "licence", "tests", "dependencies", "ci", "codeowners")


class EvidenceResult(unittest.TextTestResult):
    successful_tests = 0

    def addSuccess(self, test):
        super().addSuccess(test)
        self.successful_tests += 1


def check_revision(expected: str) -> None:
    env = os.environ.copy()
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"):
        env.pop(key, None)

    def git(*args: str) -> str:
        return subprocess.check_output(["git", "-C", str(ROOT), *args], env=env, text=True).strip()

    toplevel, revision = git("rev-parse", "--show-toplevel", "HEAD").splitlines()
    if Path(toplevel).resolve() != ROOT or revision != expected or git("status", "--porcelain", "--untracked-files=normal"):
        raise ValueError("Evidence requires a clean checkout of the expected revision.")


def test_summary(result: EvidenceResult) -> dict:
    verdict = "unknown"
    if not result.wasSuccessful():
        verdict = "fail"
    elif result.testsRun and result.successful_tests == result.testsRun and not result.skipped:
        verdict = "pass"
    return {
        "started": result.testsRun,
        "passed": result.successful_tests,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped_events": len(result.skipped),
        "expected_failures": len(result.expectedFailures),
        "unexpected_successes": len(result.unexpectedSuccesses),
        "result": verdict,
    }


def evidence_report(outcomes: list[bool], subject: dict, summary: dict, summary_sha: str) -> dict:
    observations = []
    for ident, (label, _), ok in zip(STANDARD_IDS, check_standards.CHECKS, outcomes, strict=True):
        item = {
            "id": "standard-" + ident, "standard_id": ident, "scope": "repository_structure",
            "presence": "present" if ok else "absent", "validity": "unknown",
            "execution": "not_executed", "result": "unknown", "version": subject["revision"],
            "evidence": [label], "limitations": ["File discovery does not establish correctness or execution."],
        }
        if ident == "readme":
            item["presence"] = "present" if (ROOT / "README.md").is_file() else "absent"
            item["validity"] = "valid" if ok else "invalid"
            item["limitations"] = ["Validity covers only README size and expected headings."]
        if ident == "security":
            item["presence"] = "present" if check_standards.anywhere("SECURITY.md") else "unknown"
            item["limitations"] = ["This offline check does not verify organisation-policy inheritance."]
        if ident == "tests":
            verdict = summary["result"]
            executed = verdict != "unknown" or summary["passed"] > 0 or summary["expected_failures"] > 0
            item.update(
                scope="unit_tests", validity="valid",
                execution="executed" if executed else "unknown", result=verdict,
                evidence=["unit-tests.json", "SHA-256 " + summary_sha],
                limitations=[
                    "Native unittest outcome from the same checkout; no model, customer or production execution.",
                    f"Required suite: {summary['passed']} passed, {summary['skipped_events']} skip event(s), "
                    f"{summary['expected_failures']} expected failure(s).",
                    "Document smoke tests and Customs are separate workflow steps and are outside this result.",
                ],
            )
        observations.append(item)
    return {
        "schema_version": "1.0", "generated_at": datetime.now(timezone.utc).isoformat(),
        "subject": subject, "producer": {"name": "saaf-standards", "version": "1.0"},
        "observations": observations,
    }


def write_evidence(output: Path, summary: bytes, report: dict) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError("Evidence output already exists.")
    with TemporaryDirectory(dir=output.parent) as workspace:
        staged = Path(workspace)
        (staged / "unit-tests.json").write_bytes(summary)
        (staged / "standards.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        staged.rename(output)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--expected-revision", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}", args.expected_revision):
        parser.error("--expected-revision must be a full Git commit SHA")
    output = args.output_dir.resolve()
    if output.is_relative_to(ROOT):
        parser.error("Evidence output must be outside the repository.")
    if output.exists():
        parser.error("Evidence output must not already exist.")
    action_output = os.environ.get("GITHUB_OUTPUT")
    subject = {"repository": os.environ.get("GITHUB_REPOSITORY"), "revision": args.expected_revision, "dirty": False}
    check_revision(args.expected_revision)
    suite = unittest.TestLoader().discover(str(ROOT / "tests"))
    result = unittest.TextTestRunner(verbosity=2, resultclass=EvidenceResult).run(suite)
    outcomes, placeholders = check_standards.measure()
    check_revision(args.expected_revision)

    summary = test_summary(result)
    summary_data = (json.dumps({"subject": subject, **summary}, indent=2) + "\n").encode()
    report = evidence_report(outcomes, subject, summary, hashlib.sha256(summary_data).hexdigest())
    write_evidence(output, summary_data, report)
    if action_output:
        with Path(action_output).open("a", encoding="utf-8") as stream:
            stream.write("evidence_ready=true\n")
    return int(summary["result"] != "pass" or not all(outcomes) or bool(placeholders))


if __name__ == "__main__":
    raise SystemExit(main())
