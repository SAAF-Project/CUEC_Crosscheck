"""Exercise installed PDF/DOCX/TXT parsers on generated synthetic documents.

No credentials, model calls or real input files. Unlike the unit-test parser
stand-ins, this requires the actual pinned requirements installed by CI.
"""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cuec_crosscheck import _extract_text_from_file  # noqa: E402
from docx import Document  # noqa: E402

TEXT = "UEC-01 - Review user access quarterly."


def pdf_bytes(text):
    # A single ASCII PDF page, with an ordinary text object and correct xref offsets.
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content = ("BT /F1 12 Tf 72 720 Td (" + escaped + ") Tj ET").encode("ascii")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream"]
    data, offsets = b"%PDF-1.4\n", []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += str(index).encode() + b" 0 obj\n" + obj + b"\nendobj\n"
    start = len(data)
    data += b"xref\n0 6\n0000000000 65535 f \n"
    data += b"".join(("%010d 00000 n \n" % offset).encode() for offset in offsets)
    return data + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n" + str(start).encode() + b"\n%%EOF\n"


def main():
    with tempfile.TemporaryDirectory(prefix="cuec-synthetic-documents-") as tmp:
        root = Path(tmp)
        (root / "synthetic.txt").write_text(TEXT, encoding="utf-8")
        (root / "synthetic.pdf").write_bytes(pdf_bytes(TEXT))
        document = Document()
        document.add_paragraph(TEXT)
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "AC-01"
        table.cell(0, 1).text = "Access reviewed quarterly."
        document.save(root / "synthetic.docx")
        for extension in ("txt", "pdf", "docx"):
            extracted = _extract_text_from_file(root / ("synthetic." + extension))
            assert TEXT in extracted, extension + " text was not preserved"
            if extension == "docx":
                assert "| AC-01 | Access reviewed quarterly. |" in extracted
            print(extension.upper() + ": synthetic document extraction passed")


if __name__ == "__main__":
    main()
