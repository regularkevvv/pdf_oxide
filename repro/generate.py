#!/usr/bin/env python3
"""
Regenerate the two reproducer PDFs for the cross-document font-cache collision
(issue #732). The committed doc_a.pdf / doc_b.pdf were produced by this script;
it is included so the fixtures are auditable and reproducible.

Both PDFs embed the SAME small subset of DejaVu Sans (so they render real text in
any viewer) and share an identical Type0 font dictionary shape: same /BaseFont
(/CIDFont+F1, a non-canonical subset tag), same object numbers, same /ToUnicode
object id, and the same /DW (no per-CID /W, so the descendant width metrics
match -- see README). They differ ONLY in the CID->glyph (/CIDToGIDMap) and
CID->Unicode (/ToUnicode) mappings: the same letters are encoded with different
CIDs in each file. That is what makes them collide in pdf_oxide's process-global
font cache while remaining two genuinely different fonts.

All text is fabricated; no PII. Font: DejaVu Sans (Bitstream Vera / Arev license;
the full file ships in this repo at src/fonts/assets/, with its LICENSE).

Requires: fonttools  (pip install fonttools)
"""

from pathlib import Path

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
SRC_TTF = REPO_ROOT / "src" / "fonts" / "assets" / "DejaVuSans.ttf"

DOCS = (["SUMMARY", "Document A"], ["SUMMARY", "Document B"])
ALL_CHARS = "".join(sorted(set("".join(DOCS[0] + DOCS[1]))))


def subset_font():
    """Subset DejaVu Sans to ALL_CHARS; return (font_bytes, {char: gid})."""
    font = TTFont(str(SRC_TTF))
    opt = Options()
    opt.glyph_names = True
    ss = Subsetter(options=opt)
    ss.populate(text=ALL_CHARS)
    ss.subset(font)
    tmp = HERE / "_subset.ttf"
    font.save(str(tmp))
    sub_bytes = tmp.read_bytes()

    sub = TTFont(str(tmp))
    cmap = sub.getBestCmap()
    order = sub.getGlyphOrder()
    gid = {ch: order.index(cmap[ord(ch)]) for ch in ALL_CHARS}
    tmp.unlink(missing_ok=True)
    return sub_bytes, gid


def build(lines, cid_base, sub_bytes, gid):
    # distinct chars in first-appearance order; CID = cid_base + index
    chars = []
    for ch in "".join(lines):
        if ch not in chars:
            chars.append(ch)
    cid = {ch: cid_base + i for i, ch in enumerate(chars)}
    maxcid = max(cid.values())

    # /CIDToGIDMap: 2 bytes (big-endian GID) per CID slot
    m = bytearray(2 * (maxcid + 1))
    for ch, c in cid.items():
        m[2 * c] = (gid[ch] >> 8) & 0xFF
        m[2 * c + 1] = gid[ch] & 0xFF
    cid2gid = bytes(m)

    # content stream: 2-byte CIDs, one Tj per line
    content = "BT\n/F1 24 Tf\n30 TL\n72 700 Td\n"
    for ln in lines:
        content += "<" + "".join(f"{cid[c]:04X}" for c in ln) + "> Tj\nT*\n"
    content += "ET"
    content = content.encode("latin-1")

    # /ToUnicode CMap: CID -> Unicode (the only text-recovery path here)
    bf = "\n".join(f"<{cid[c]:04X}> <{ord(c):04X}>" for c in chars)
    cmap = (
        "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
        "/CIDSystemInfo <</Registry (Adobe) /Ordering (UCS) /Supplement 0>> def\n"
        "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
        "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
        f"{len(chars)} beginbfchar\n{bf}\nendbfchar\n"
        "endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend"
    ).encode("latin-1")

    # object bodies; object numbers are IDENTICAL across both files
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content),
        b"<< /Type /Font /Subtype /Type0 /BaseFont /CIDFont+F1 /Encoding /Identity-H "
        b"/DescendantFonts [6 0 R] /ToUnicode 8 0 R >>",
        b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /CIDFont+F1 "
        b"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
        b"/FontDescriptor 7 0 R /DW 750 /CIDToGIDMap 9 0 R >>",
        b"<< /Type /FontDescriptor /FontName /CIDFont+F1 /Flags 4 "
        b"/FontBBox [-1021 -463 1793 1232] /ItalicAngle 0 /Ascent 928 /Descent -236 "
        b"/CapHeight 928 /StemV 80 /FontFile2 10 0 R >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(cmap), cmap),
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(cid2gid), cid2gid),
        b"<< /Length %d /Length1 %d >>\nstream\n%s\nendstream"
        % (len(sub_bytes), len(sub_bytes), sub_bytes),
    ]

    out = bytearray(b"%PDF-1.7\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    n = len(objs) + 1
    out += b"xref\n0 %d\n0000000000 65535 f \n" % n
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (n, xref)
    return bytes(out)


def main():
    sub_bytes, gid = subset_font()
    # Same embedded font + same letters; DIFFERENT CIDs => different
    # /ToUnicode and /CIDToGIDMap (disjoint CID ranges: 0x21.. vs 0x290..).
    (HERE / "doc_a.pdf").write_bytes(build(DOCS[0], 0x21, sub_bytes, gid))
    (HERE / "doc_b.pdf").write_bytes(build(DOCS[1], 0x0290, sub_bytes, gid))
    print(f"wrote doc_a.pdf and doc_b.pdf (embedded DejaVu subset, {len(sub_bytes)} bytes)")


if __name__ == "__main__":
    main()
