"""Exercise the native pypdf intake and the normal Incomplete output contract."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, IndirectObject, NameObject, NumberObject

from pdf_intake import PDFIntakeError, extract_pdf_text
from test_cuec_crosscheck import DESCRIPTIONS, ORG_DESCRIPTIONS, REFS, FakeModel, crosscheck_answer, run_agent


def mapping(**values):
    return DictionaryObject({NameObject(f"/{key}"): value for key, value in values.items()})


def name(value):
    return NameObject("/" + value)


def stream(data, **values):
    item = DecodedStreamObject()
    item.set_data(data)
    item.update(mapping(**values))
    return item


TEXT = b"BT /F1 12 Tf 24 100 Td (Review quarterly.) Tj ET"
DRAW = b"q 12 0 0 12 30 42 cm /Paint Do Q"
INLINE = b"q 12 0 0 12 30 42 cm BI /W 1 /H 1 /CS /RGB /BPC 8 ID \x00\x00\x00\nEI Q"
BOX = ArrayObject([NumberObject(i) for i in (0, 0, 1, 1)])
MISSING_STREAM = object()


def write_pdf(path, contents, *, form=None, annotation=None, title=None):
    writer = PdfWriter()
    if title is not None:
        writer.add_metadata({"/Title": title})
    font = mapping(Type=name("Font"), Subtype=name("Type1"), BaseFont=name("Helvetica"))
    bitmap = stream(b"\x00\x00\x00", Type=name("XObject"), Subtype=name("Image"),
                    Width=NumberObject(1), Height=NumberObject(1),
                    ColorSpace=name("DeviceRGB"), BitsPerComponent=NumberObject(8))
    paint = writer._add_object(bitmap)
    tile = writer._add_object(stream(b"/Raster Do", Type=name("Pattern"), PatternType=NumberObject(1),
                                     PaintType=NumberObject(1), TilingType=NumberObject(1), BBox=BOX,
                                     XStep=NumberObject(1), YStep=NumberObject(1),
                                     Resources=mapping(XObject=mapping(Raster=paint))))
    if form is not None:
        paint = writer._add_object(stream(form, Type=name("XObject"), Subtype=name("Form"),
                                          BBox=BOX, Resources=mapping(Font=mapping(F1=font),
                                                                      XObject=mapping(Child=paint))))
    for body in contents:
        page = writer.add_blank_page(width=300, height=180)
        page[name("Resources")] = mapping(Font=mapping(F1=font), XObject=mapping(Paint=paint),
                                          Pattern=mapping(Tile=tile))
        if body is MISSING_STREAM:
            page[name("Contents")] = IndirectObject(90000, 0, writer)
        elif isinstance(body, tuple):
            page[name("Contents")] = ArrayObject([
                writer._add_object(stream(part)) if isinstance(part, bytes) else part for part in body
            ])
        elif body is not None:
            page[name("Contents")] = writer._add_object(stream(body))
    if annotation is not None:
        item = mapping(Type=name("Annot"), Subtype=name(annotation),
                       Rect=ArrayObject([NumberObject(i) for i in (24, 80, 115, 116)]))
        if annotation == "Stamp":
            appearance = stream(b"/Raster Do", Type=name("XObject"), Subtype=name("Form"),
                                BBox=BOX, Resources=mapping(XObject=mapping(Raster=bitmap)))
            item[name("AP")] = mapping(N=writer._add_object(appearance))
        page[name("Annots")] = ArrayObject([writer._add_object(item)])
    writer.write(path)


class NativePDFIntakeTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.pdf = self.root / "report.pdf"

    def test_digital_and_blank_pages_ignore_unused_inventory_and_normal_link(self):
        write_pdf(self.pdf, [TEXT, None, TEXT], annotation="Link")
        original = self.pdf.read_bytes()
        self.assertEqual(extract_pdf_text(self.pdf), "Review quarterly.\n\nReview quarterly.")
        self.assertEqual(self.pdf.read_bytes(), original)

    def test_raster_on_same_or_later_page(self):
        for streams, page in (([DRAW], 1), ([TEXT + b"\n" + DRAW], 1), ([TEXT, None, DRAW], 3)):
            with self.subTest(page=page, streams=streams):
                write_pdf(self.pdf, streams)
                with self.assertRaisesRegex(PDFIntakeError, f"raster image.*physical PDF page {page}"):
                    extract_pdf_text(self.pdf)

    def test_nested_form_images_are_detected(self):
        for form in (b"/Child Do", INLINE):
            with self.subTest(form=form):
                write_pdf(self.pdf, [TEXT, DRAW], form=form)
                with self.assertRaisesRegex(PDFIntakeError, "raster image.*physical PDF page 2"):
                    extract_pdf_text(self.pdf)

    def test_form_with_text_and_an_unused_image_resource_is_readable(self):
        write_pdf(self.pdf, [b"/Paint Do"], form=TEXT)
        self.assertIn("Review quarterly.", extract_pdf_text(self.pdf))

    def test_page_inline_image_is_detected(self):
        write_pdf(self.pdf, [TEXT + b"\n" + INLINE])
        with self.assertRaisesRegex(PDFIntakeError, "raster image.*physical PDF page 1"):
            extract_pdf_text(self.pdf)

    def test_selected_tiling_patterns_are_refused(self):
        for paint in (b"/Pattern cs /Tile scn 24 42 12 12 re f",
                      b"/Pattern CS /Tile SCN 24 42 12 12 re S"):
            with self.subTest(paint=paint):
                write_pdf(self.pdf, [TEXT, paint])
                with self.assertRaisesRegex(PDFIntakeError, "tiling pattern.*physical PDF page 2"):
                    extract_pdf_text(self.pdf)

    def test_annotation_appearance_is_refused(self):
        write_pdf(self.pdf, [TEXT], annotation="Stamp")
        with self.assertRaisesRegex(PDFIntakeError, "annotation with its own appearance.*physical PDF page 1"):
            extract_pdf_text(self.pdf)

    def test_dangling_content_does_not_look_like_a_blank_page(self):
        write_pdf(self.pdf, [TEXT, None, MISSING_STREAM])
        with self.assertRaisesRegex(PDFIntakeError, "unreadable content.*physical PDF page 3"):
            extract_pdf_text(self.pdf)

    def test_multiple_declared_streams_must_all_be_readable(self):
        write_pdf(self.pdf, [(TEXT, TEXT)])
        self.assertEqual(extract_pdf_text(self.pdf), "Review quarterly.Review quarterly.")
        write_pdf(self.pdf, [TEXT, (TEXT, NumberObject(900))])
        with self.assertRaisesRegex(PDFIntakeError, "unreadable content.*physical PDF page 2"):
            extract_pdf_text(self.pdf)

    def test_cli_replaces_previous_green_for_each_pdf_input_before_provider(self):
        id_ = "UEC-01"
        control = REFS[id_]
        row = {"cuec_id": id_, "cuec_description": DESCRIPTIONS[id_], "match_status": "Matched",
               "org_control_ref": control, "org_control_description": ORG_DESCRIPTIONS[control],
               "rationale": "synthetic"}
        line = f"{id_}: {DESCRIPTIONS[id_]}".encode("ascii")
        vendor = self.root / "digital.pdf"
        write_pdf(vendor, [b"BT /F1 12 Tf 24 100 Td (" + line + b") Tj ET", None])
        write_pdf(self.pdf, [TEXT, DRAW])
        for side, role in (("vendor", "vendor report"), ("org", "organizational report")):
            with self.subTest(role=role):
                out = self.root / side
                previous = FakeModel(json.dumps([id_]), crosscheck_answer(rows=[row]))
                code, _, _ = run_agent(previous, vendor=vendor, out=out)
                self.assertEqual(code, 0)
                meta_path = out / "run_metadata.json"
                green = json.loads(meta_path.read_text())
                self.assertEqual(green["status"], "Green")

                refused = FakeModel("[]", crosscheck_answer(rows=[]))
                code, _, attempts = run_agent(refused, out=out, **{side: self.pdf})
                self.assertEqual(code, 2)
                self.assertEqual(attempts, [])
                self.assertEqual(refused.client_options, [])
                meta = json.loads(meta_path.read_text())
                self.assertNotEqual(meta["run_id"], green["run_id"])
                self.assertEqual((meta["status"], meta["phase"], meta["model_attempts"]), ("Incomplete", "failed", 0))
                self.assertEqual(meta["model_stages_completed"], 0)
                self.assertIsNone(meta["input_text_sha256"])
                self.assertIn(f"the {role} PDF", meta["problems"][0])
                self.assertIn("physical PDF page 2", meta["problems"][0])
                self.assertFalse(meta["gap_findings_exported"])
                self.assertEqual(json.loads((out / "gap_findings.json").read_text()), [])
                with (out / "cuec_matches.csv").open() as file:
                    self.assertEqual(list(csv.DictReader(file)), [])
                for file in ("report.html", "cuec_matches.md"):
                    self.assertIn("UNABLE TO CONCLUDE", (out / file).read_text())
