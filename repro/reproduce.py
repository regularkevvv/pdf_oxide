#!/usr/bin/env python3
"""
Reproduce the pdf_oxide cross-document font-cache collision (issue #732).

    pip install "pdf_oxide==0.3.63"     # or any version <= 0.3.63
    python reproduce.py

Both PDFs share /BaseFont /CIDFont+F1 and the same /ToUnicode object id but carry
different glyph->Unicode mappings. Extract each ALONE and both are correct.
Extract them BACK-TO-BACK in one process and the second one inherits the first's
cached /ToUnicode and comes out garbled -- the bug. (Order-independent: whichever
file is processed second garbles.)

Expected output on pdf_oxide <= 0.3.63:

    doc_a.pdf  OK       'SUMMARY Document A'
    doc_b.pdf  GARBLED  'ʐʑʒʒʓʔʕ ʖʗʘʙʚʛʜʝʞʟ'
    1/2 garbled

Oracle: a correct extraction contains the header "SUMMARY"; a collision-garbled
one does not. poppler `pdftotext` and PyMuPDF extract both correctly.
"""

import sys
from pathlib import Path

import pdf_oxide

HERE = Path(__file__).resolve().parent
FILES = [HERE / "doc_a.pdf", HERE / "doc_b.pdf"]


def extract(path):
    doc = pdf_oxide.PdfDocument.from_bytes(path.read_bytes())
    pages = doc.page_count() if callable(getattr(doc, "page_count", None)) else doc.page_count
    return "\n".join(str(doc.to_plain_text(i)) for i in range(pages))


def main():
    print(f"pdf_oxide {getattr(pdf_oxide, '__version__', '?')}")
    print("Extracting both files back-to-back in ONE process:\n")
    garbled = 0
    for path in FILES:
        text = extract(path).replace("\n", " ").strip()
        ok = "SUMMARY" in text
        garbled += not ok
        print(f"  {path.name}  {'OK     ' if ok else 'GARBLED'}  {text!r}")
    print(f"\n{garbled}/{len(FILES)} garbled.")
    if garbled:
        print("BUG REPRODUCED: same-named fonts collide in the process-global cache.")
    else:
        print("No collision (fixed build, or fonts processed in isolation).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
