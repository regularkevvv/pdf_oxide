# Reproducer: cross-document font-cache collision (issue #732)

Two minimal PDFs that demonstrate garbled Type0/Identity-H text extraction when
several PDFs sharing a `/BaseFont` name are processed in the **same process**.

## Files

| file | what it is |
|------|------------|
| `doc_a.pdf` | renders & extracts **"SUMMARY / Document A"** |
| `doc_b.pdf` | renders & extracts **"SUMMARY / Document B"** |
| `reproduce.py` | extracts both back-to-back in one process (the bug) |
| `generate.py` | regenerates the two PDFs (auditable; needs `fonttools`) |

Both PDFs embed a small **DejaVu Sans** subset, so they render real text in any
viewer. They share an identical Type0 font dictionary — same `/BaseFont`
(`/CIDFont+F1`, a non-canonical subset tag some generators emit), same object
numbers, same `/ToUnicode` object id — and differ **only** in the CID→glyph
(`/CIDToGIDMap`) and CID→Unicode (`/ToUnicode`) mappings: the same letters are
encoded with different CIDs in each file.

## Reproduce

```console
$ pip install "pdf_oxide==0.3.63"     # any version <= 0.3.63
$ python reproduce.py
pdf_oxide 0.3.63
Extracting both files back-to-back in ONE process:

  doc_a.pdf  OK       'SUMMARY Document A'
  doc_b.pdf  GARBLED  'ʐʑʒʒʓʔʕ ʖʗʘʙʚʛʜʝʞʟ'

1/2 garbled.
BUG REPRODUCED: same-named fonts collide in the process-global cache.
```

Each file **alone** extracts correctly (try `reproduce.py` on one file, or use
poppler `pdftotext` / PyMuPDF). The garble appears only when both are processed
in one long-lived process: the second inherits the first's cached `/ToUnicode`.
Its CIDs aren't in that map, so they fall through to CID-as-Unicode
(`0x0290…` → `ʐʑʒ…`). Order-independent — whichever file is processed second
garbles.

## Why it happens

The process-global font cache keys fonts by an identity hash that folds the
`/ToUnicode` **reference** (object id/gen) but not its **bytes**, and excludes
only *canonical* `AAAAAA+` subset fonts from cross-document sharing. The
non-canonical `/CIDFont+F1` tag stays shareable, and a common template reuses
the same `/ToUnicode` object number, so two different fonts hash identically.
(Related hardening: #595, #597, #598.)

## Note for whoever turns this into a fixture

The two fonts must also have **matching (or absent) descendant width metrics**.
These PDFs use only `/DW` and no per-CID `/W`; adding a *differing* `/W` array
makes the identity hash separate the fonts (since #598 folds `/W`), so the
collision no longer triggers. Keep `/W` absent/identical to reproduce.

## Synthetic / license

All text is fabricated — no PII. The embedded font is a subset of **DejaVu Sans**
(Bitstream Vera + Arev license); the full font and its LICENSE ship in this repo
under `src/fonts/assets/`.
