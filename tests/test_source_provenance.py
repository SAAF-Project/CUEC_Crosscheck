"""Offline byte provenance checks through the ordinary run and native parsers."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from docx import Document
from pypdf import PdfReader

from test_cuec_crosscheck import (
    DESCRIPTIONS, ORG_DESCRIPTIONS, REFS, FakeModel, agent, crosscheck_answer, run_agent,
)
from test_native_pdf_intake import write_pdf


CUEC = "UEC-01"
CONTROL = REFS[CUEC]
VENDOR_LINE = f"{CUEC}: {DESCRIPTIONS[CUEC]}"
ORG_LINE = f"{CONTROL}: {ORG_DESCRIPTIONS[CONTROL]}"
ROW = {
    "cuec_id": CUEC, "cuec_description": DESCRIPTIONS[CUEC], "match_status": "Matched",
    "org_control_ref": CONTROL, "org_control_description": ORG_DESCRIPTIONS[CONTROL], "rationale": "synthetic",
}


def vendor_pdf(path, title, line=VENDOR_LINE):
    operator = f"BT /F1 12 Tf 24 100 Td ({line}) Tj ET".encode("ascii")
    write_pdf(path, [operator], title=title)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class SourceProvenanceTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.vendor = self.root / "vendor.pdf"
        vendor_pdf(self.vendor, "Synthetic native title A")
        self.org = self.root / "organization.txt"
        self.org.write_text(ORG_LINE, encoding="utf-8")
        self.output = self.root / "output"

    def run_sources(self, *, vendor=None, org=None, key="sk-ant-test-not-a-real-key"):
        model = FakeModel(json.dumps([CUEC]), crosscheck_answer(rows=[ROW]))
        code, out, _ = run_agent(model, vendor=vendor or self.vendor, org=org or self.org,
                                 out=self.output, key=key)
        return code, json.loads((out / "run_metadata.json").read_text()), model

    def assert_file(self, metadata, role, status, data=None):
        self.assertEqual(metadata["input_files"][role], {
            "status": status, "sha256": digest(data) if data is not None else None,
            "size_bytes": len(data) if data is not None else None,
        })

    def assert_stopped(self, code, metadata, model):
        self.assertEqual(code, 2)
        self.assertEqual((metadata["status"], metadata["phase"], metadata["model_attempts"]),
                         ("Incomplete", "failed", 0))
        self.assertFalse(metadata["model_outcome_uncertain"])
        self.assertFalse(metadata["gap_findings_exported"])
        self.assertIsNone(metadata["input_text_sha256"])
        self.assertEqual(model.client_options, [])
        self.assertEqual(model.requests, [])
        self.assertEqual(json.loads((self.output / "gap_findings.json").read_text()), [])

    def test_native_pdf_metadata_changes_file_hash_only(self):
        revised = self.root / "revised.pdf"
        vendor_pdf(revised, "Synthetic native title B")
        original_code, original, original_model = self.run_sources()
        revised_code, changed, revised_model = self.run_sources(vendor=revised)
        self.assertEqual((original_code, original["status"], revised_code, changed["status"]), (0, "Green", 0, "Green"))
        self.assertNotEqual(PdfReader(self.vendor).metadata.title, PdfReader(revised).metadata.title)
        self.assertNotEqual(self.vendor.read_bytes(), revised.read_bytes())
        self.assert_file(original, "vendor", "accepted", self.vendor.read_bytes())
        self.assert_file(changed, "vendor", "accepted", revised.read_bytes())
        self.assert_file(changed, "organization", "accepted", self.org.read_bytes())
        self.assertEqual(original["input_text_sha256"], changed["input_text_sha256"])
        self.assertEqual(changed["input_text_sha256"], {
            "vendor": digest(VENDOR_LINE.encode()), "organization": digest(ORG_LINE.encode()),
        })
        outputs = b"".join(path.read_bytes() for path in self.output.iterdir())
        for title in ("Synthetic native title A", "Synthetic native title B"):
            self.assertNotIn(title, json.dumps([original_model.requests, revised_model.requests]))
            self.assertNotIn(title.encode(), outputs)

    def test_path_replaced_between_capture_and_parser_uses_captured_pdf(self):
        original = self.vendor.read_bytes()
        replacement = self.root / "replacement.pdf"
        vendor_pdf(replacement, "Replacement title", "UEC-99: Different physical source.")
        real_extract = agent.extract_pdf_stream

        def replace_before_parse(source):
            replacement.replace(self.vendor)
            return real_extract(source)

        with mock.patch.object(agent, "extract_pdf_stream", side_effect=replace_before_parse) as parse:
            code, metadata, model = self.run_sources()
        parse.assert_called_once()
        self.assertEqual((code, metadata["status"]), (0, "Green"))
        self.assertNotEqual(self.vendor.read_bytes(), original)
        self.assert_file(metadata, "vendor", "accepted", original)
        self.assertEqual(metadata["input_text_sha256"]["vendor"], digest(VENDOR_LINE.encode()))
        self.assertIn(VENDOR_LINE, json.dumps(model.requests))
        self.assertNotIn("UEC-99", json.dumps(model.requests))

    def test_docx_and_txt_byte_hashes_preserve_text_extraction(self):
        vendor = self.root / "vendor.TXT"
        vendor.write_bytes(f"{CUEC}:\r\n{DESCRIPTIONS[CUEC]}\r\n".encode())
        org = self.root / "controls.DOCX"
        document = Document()
        document.add_paragraph("Organizational controls")
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).text = CONTROL
        table.cell(0, 1).text = ORG_DESCRIPTIONS[CONTROL]
        document.save(org)
        code, metadata, _ = self.run_sources(vendor=vendor, org=org)
        self.assertEqual((code, metadata["status"]), (0, "Green"))
        self.assert_file(metadata, "vendor", "accepted", vendor.read_bytes())
        self.assert_file(metadata, "organization", "accepted", org.read_bytes())
        self.assertEqual(metadata["input_text_sha256"], {
            "vendor": digest(f"{CUEC}:\n{DESCRIPTIONS[CUEC]}\n".encode()),
            "organization": digest(f"Organizational controls\n| {CONTROL} | {ORG_DESCRIPTIONS[CONTROL]} |".encode()),
        })

    def test_docx_tables_stay_with_their_own_cuec_headings(self):
        vendor = self.root / "vendor.docx"
        document = Document()
        document.add_heading("UEC-01: Access reviews", level=1)
        first = "System owners review user access every quarter."
        table = document.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Requirement"
        table.cell(0, 1).text = "Details"
        table.cell(1, 0).text = "Access"
        table.cell(1, 1).text = first.replace(" every", "\nevery")
        document.add_paragraph("Retain the review record.")
        document.add_heading("UEC-02: Recovery exercises", level=1)
        second = "Recovery teams test restored backups twice a year."
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "Recovery"
        table.cell(0, 1).text = second
        document.add_paragraph("Retain the exercise record.")
        document.save(vendor)

        text = agent._extract_text_from_file(vendor)
        self.assertEqual(text, "\n".join([
            "UEC-01: Access reviews",
            "| Requirement | Details |",
            f"| Access | {first} |",
            "Retain the review record.",
            "UEC-02: Recovery exercises",
            f"| Recovery | {second} |",
            "Retain the exercise record.",
        ]))
        matches = [
            {"cuec_id": "UEC-01", "cuec_description": first},
            {"cuec_id": "UEC-02", "cuec_description": second},
        ]
        self.assertEqual(agent.verify_descriptions(matches, text), [])
        self.assertEqual(agent.verify_descriptions([
            {"cuec_id": "UEC-01", "cuec_description": second},
            {"cuec_id": "UEC-02", "cuec_description": first},
        ], text), [
            "UEC-01: cuec_description is not word for word under UEC-01 in the vendor report",
            "UEC-02: cuec_description is not word for word under UEC-02 in the vendor report",
        ])

    def test_invalid_source_stops_before_credentials_and_preserves_partial_intake_evidence(self):
        invalid = self.root / "invalid.pdf"
        invalid.write_bytes(b"%PDF-1.4\nThis synthetic PDF is incomplete.\n")
        _, old_metadata, _ = self.run_sources()
        with mock.patch.object(agent.os.environ, "get", wraps=agent.os.environ.get) as env_get:
            code, metadata, model = self.run_sources(org=invalid, key="")
        self.assert_stopped(code, metadata, model)
        self.assertNotIn(mock.call("ANTHROPIC_API_KEY"), env_get.call_args_list)
        self.assertNotEqual(metadata["run_id"], old_metadata["run_id"])
        self.assertIn("organizational report", metadata["problems"][0])
        self.assert_file(metadata, "vendor", "accepted", self.vendor.read_bytes())
        self.assert_file(metadata, "organization", "rejected", invalid.read_bytes())

    def test_interrupted_source_stops_before_credentials(self):
        for interrupt_at, data in (("_open_report_nonblocking", None), ("extract_pdf_stream", self.vendor.read_bytes())):
            with self.subTest(interrupt_at=interrupt_at), \
                    mock.patch.object(agent, interrupt_at, side_effect=KeyboardInterrupt), \
                    mock.patch.object(agent.os.environ, "get", wraps=agent.os.environ.get) as env_get:
                code, metadata, model = self.run_sources(key="")
                self.assert_stopped(code, metadata, model)
                self.assertNotIn(mock.call("ANTHROPIC_API_KEY"), env_get.call_args_list)
                self.assertIn("interrupted", metadata["problems"][0])
                self.assert_file(metadata, "vendor", "interrupted", data)
                self.assert_file(metadata, "organization", "not_attempted")

    def test_uncaptured_inputs_have_distinct_statuses_without_a_hash(self):
        directory = self.root / "directory.pdf"
        directory.mkdir()
        unsupported = self.root / "unsupported.bin"
        unsupported.write_bytes(self.vendor.read_bytes())
        for status, path, expected in (("missing", self.root / "missing.pdf", 1),
                                       ("not_regular", directory, 1),
                                       ("unsupported_format", unsupported, 2)):
            with self.subTest(status=status):
                code, metadata, model = self.run_sources(vendor=path)
                self.assertEqual((code, metadata["status"], metadata["model_attempts"]), (expected, "Incomplete", 0))
                self.assertEqual(model.client_options, [])
                self.assert_file(metadata, "vendor", status)
                self.assert_file(metadata, "organization", "not_attempted")
        with mock.patch.object(agent, "_open_report_nonblocking", side_effect=PermissionError):
            code, metadata, model = self.run_sources()
        self.assert_stopped(code, metadata, model)
        self.assert_file(metadata, "vendor", "unreadable")

    def test_read_limit_applies_when_descriptor_size_understates_content(self):
        info = self.vendor.stat()
        with mock.patch.object(agent, "MAX_INPUT_BYTES", 16), \
                mock.patch.object(agent.os, "fstat", return_value=mock.Mock(st_mode=info.st_mode, st_size=4)), \
                mock.patch.object(agent, "_extract_text_from_file") as parse:
            code, metadata, model = self.run_sources()
        parse.assert_not_called()
        self.assert_stopped(code, metadata, model)
        self.assert_file(metadata, "vendor", "too_large")
