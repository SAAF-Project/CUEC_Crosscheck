"""Ordinary CLI checks for one writer per selected local output directory."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class OutputDirectoryTests(unittest.TestCase):
    def run_with_missing_reports(self, directory):
        return subprocess.run(
            [sys.executable, "-B", str(ROOT / "cuec_crosscheck.py"),
             "--vendor-report", str(directory.parent / "missing-vendor.txt"),
             "--org-report", str(directory.parent / "missing-organization.txt"),
             "--output-dir", str(directory)],
            text=True,
            capture_output=True,
            timeout=10,
        )

    def test_existing_run_is_untouched_until_the_active_writer_releases_the_lock(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "evidence"
            output.mkdir()
            prior = {
                "run_metadata.json": b'{"run_id":"prior-synthetic-run","status":"Green"}',
                "gap_findings.json": b"[]",
                "cuec_matches.md": b"Prior synthetic review.",
            }
            for name, content in prior.items():
                (output / name).write_bytes(content)
            with (output / ".cuec-run.lock").open("a+b") as lock:
                if os.name == "nt":
                    import msvcrt
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

                refused = self.run_with_missing_reports(output)
                self.assertEqual({name: (output / name).read_bytes() for name in prior}, prior)
                self.assertEqual(refused.returncode, 2)
                self.assertIn("could not lock the output directory", refused.stderr)

            retried = self.run_with_missing_reports(output)
            self.assertEqual(retried.returncode, 1)
            metadata = json.loads((output / "run_metadata.json").read_bytes())
            self.assertNotEqual(metadata["run_id"], "prior-synthetic-run")
            self.assertEqual(metadata["status"], "Incomplete")
            self.assertEqual(metadata["input_files"]["vendor"]["status"], "missing")
            self.assertEqual(metadata["model_attempts"], 0)


if __name__ == "__main__":
    unittest.main()
