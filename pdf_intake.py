"""Use pypdf's parsed page operations to screen the supported text intake."""
from pathlib import Path
from typing import BinaryIO


class PDFIntakeError(ValueError):
    """A safe, operator-facing description of unassessed PDF content."""


def extract_pdf_text(path: Path) -> str:
    with path.open("rb") as source:
        return extract_pdf_stream(source)


def extract_pdf_stream(source: BinaryIO) -> str:
    """Screen and extract from an already-open binary stream."""
    from pypdf import PdfReader
    from pypdf.generic import ArrayObject, ContentStream, NameObject, StreamObject

    def check_stream(stream, resources, active):
        if stream is None:
            return
        for operands, operator in stream.operations:
            if operator == b"INLINE IMAGE":
                raise PDFIntakeError("contains raster image content")
            if operator in (b"scn", b"SCN") and operands and isinstance(operands[-1], NameObject):
                pattern = resources["/Pattern"][operands[-1]]
                if pattern["/PatternType"] == 1:
                    raise PDFIntakeError("selects a tiling pattern outside PDF text intake")
                if pattern["/PatternType"] != 2:
                    raise PDFIntakeError("has an unsupported PDF pattern")
            if operator != b"Do":
                continue
            target = resources["/XObject"][operands[0]]
            if not isinstance(target, StreamObject) or target.get("/Subtype") not in ("/Form", "/Image"):
                raise PDFIntakeError("has unsupported external content")
            if target.get("/Subtype") == "/Image":
                raise PDFIntakeError("contains raster image content")
            key = id(target)
            if key in active:
                raise PDFIntakeError("has a circular form reference")
            nested = target["/Resources"] if "/Resources" in target else resources
            check_stream(ContentStream(target, reader), nested, active | {key})

    reader = PdfReader(source, strict=True)
    pages = reader.pages
    if len(pages) != reader.root_object["/Pages"]["/Count"]:
        raise PDFIntakeError("has an incomplete page tree")
    text = []
    for number, page in enumerate(pages, start=1):
        try:
            if any("/AP" in annotation.get_object() for annotation in (page.annotations or [])):
                raise PDFIntakeError("contains an annotation with its own appearance")
            contents = page["/Contents"] if "/Contents" in page else None
            # pypdf can silently ignore non-stream entries while joining a /Contents array.
            if isinstance(contents, ArrayObject) and any(
                not isinstance(entry.get_object(), StreamObject) for entry in contents
            ):
                raise PDFIntakeError("has unreadable content")
            check_stream(page.get_contents(), page["/Resources"] if "/Resources" in page else {}, set())
            text.append(page.extract_text() or "")
        except PDFIntakeError as exc:
            raise PDFIntakeError(f"{exc} on physical PDF page {number}") from exc
        except Exception as exc:
            raise PDFIntakeError(f"has unreadable content on physical PDF page {number}") from exc
    return "\n".join(text)
