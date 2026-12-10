"""Render positioned layout items to a print PDF (real text layer, vector symbols and barcodes)
and rasterise the *same* PDF to the PNG proof.

* Text: embedded, subset Arial / Yu Gothic, extractable (ToUnicode fixed for '-' and ' ').
* Symbols: vector paths (letters inside symbols are outlines, not text).
* Barcodes: vector modules aligned to the 300 dpi pixel grid, so the PNG is pixel-exact.
* Die line: light-grey rounded outline (proof convention; below the verifier's ink threshold).
The PDF is deterministic for identical input (fixed metadata, no new IDs).
"""
from __future__ import annotations

import re

import fitz

from . import config as C
from . import symbols
from .layout import LayoutResult

FONT_ALIAS = {"regular": "LTArial", "bold": "LTArialBd", "ja": "LTYuGoM", "ja_bold": "LTYuGoB"}
DIE_GREY = (0.72,)
FIXED_PDF_DATE = "D:20261129000000Z"
# Glyphs shared by several code points get the "wrong" reverse mapping in MuPDF's ToUnicode
# (Arial: hyphen -> U+00AD, space -> U+00A0, middle dot -> U+A78F; Yu Gothic: hyphen -> U+2011).
TOUNICODE_FIX = {"00ad": "002d", "00a0": "0020", "a78f": "00b7", "2011": "002d"}


def _fix_tounicode(doc: fitz.Document) -> None:
    """Rewrite ambiguous ToUnicode entries so copy/paste and text extraction are exact."""
    for xref in range(1, doc.xref_length()):
        try:
            kind, val = doc.xref_get_key(xref, "ToUnicode")
        except Exception:  # noqa: BLE001 - non-dict objects
            continue
        if kind != "xref":
            continue
        txr = int(val.split()[0])
        s = doc.xref_stream(txr).decode("latin-1")
        new = s
        for bad, good in TOUNICODE_FIX.items():
            new = re.sub(rf"^(<[0-9a-fA-F]+>) <{bad}>$", rf"\1 <{good}>", new, flags=re.M | re.I)
        if new != s:
            doc.update_stream(txr, new.encode("latin-1"))


def _runs(row) -> list[tuple[int, int]]:
    """Runs of dark modules in one row -> [(start, length)]."""
    runs, start = [], None
    for i, v in enumerate(list(row) + [0]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            runs.append((start, i - start))
            start = None
    return runs


def _draw_items(page: fitz.Page, layout: LayoutResult) -> None:
    W, H = layout.size_pt
    shape = page.new_shape()
    r = 2.0 * C.MM
    shape.draw_rect(fitz.Rect(0.4, 0.4, W - 0.4, H - 0.4), radius=(r / W, r / H))
    shape.finish(color=DIE_GREY, width=0.6)
    for it in layout.items:
        x0, y0, x1, y1 = it.rect
        if it.kind == "glyph":
            symbols.draw(shape, it.data["glyph"], fitz.Rect(x0, y0, x1, y1))
        elif it.kind == "rule":
            shape.draw_line(fitz.Point(x0, y0), fitz.Point(x1, y1))
            shape.finish(color=(0,), width=it.data.get("width", 0.5))
        elif it.kind == "dm":
            X = it.data["module"]
            for ri, row in enumerate(it.data["modules"]):
                for start, n in _runs(row):
                    shape.draw_rect(fitz.Rect(x0 + start * X, y0 + ri * X, x0 + (start + n) * X, y0 + (ri + 1) * X))
            shape.finish(color=None, fill=(0,), width=0)
        elif it.kind == "bars":
            X = it.data["module"]
            for start, n in _runs([c == "1" for c in it.data["bars"]]):
                shape.draw_rect(fitz.Rect(x0 + start * X, y0, x0 + (start + n) * X, y1))
            shape.finish(color=None, fill=(0,), width=0)
    shape.commit()
    for it in layout.items:
        if it.kind == "text":
            hide = it.data.get("hide")
            page.insert_text(fitz.Point(it.data["x"], it.data["baseline"]), it.data["text"],
                             fontname=FONT_ALIAS[it.data["font"]], fontsize=it.data["size"],
                             color=(1, 1, 1) if hide == "white_text" else (0, 0, 0),
                             render_mode=3 if hide == "invisible" else 0)
    boxes = [it for it in layout.items if it.kind == "text" and it.data.get("hide") == "white_box"]
    if boxes:                         # simulated artwork error: an opaque white box left over the text
        shape = page.new_shape()
        for it in boxes:
            x0, y0, x1, y1 = it.rect
            shape.draw_rect(fitz.Rect(x0 - 0.4, y0 - 0.4, x1 + 0.4, y1 + 0.4))
        shape.finish(color=None, fill=(1, 1, 1), width=0)
        shape.commit()


def render_pdf(layout: LayoutResult, title: str, subject: str) -> bytes:
    """Create the label PDF (bytes)."""
    W, H = layout.size_pt
    doc = fitz.open()
    page = doc.new_page(width=W, height=H)
    for key in sorted({it.data["font"] for it in layout.items if it.kind == "text"}):
        page.insert_font(fontname=FONT_ALIAS[key], fontfile=str(C.FONTS[key]))
    _draw_items(page, layout)
    doc.set_metadata({"title": title, "author": "LabelTwin PoC (synthetic demo data)", "subject": subject,
                      "keywords": "synthetic demo label; not for clinical use", "creator": "LabelTwin compiler",
                      "producer": "PyMuPDF", "creationDate": FIXED_PDF_DATE, "modDate": FIXED_PDF_DATE})
    doc.subset_fonts()
    _fix_tounicode(doc)
    data = doc.tobytes(garbage=4, deflate=True, no_new_id=True)
    doc.close()
    return data


def rasterise(pdf_bytes: bytes, dpi: int = C.RASTER_DPI) -> bytes:
    """PNG (8-bit grayscale) rasterised from the PDF at ``dpi``."""
    doc = fitz.open("pdf", pdf_bytes)
    pix = doc[0].get_pixmap(dpi=dpi, colorspace=fitz.csGRAY, alpha=False)
    pix.set_dpi(dpi, dpi)
    png = pix.tobytes("png")
    doc.close()
    return png
