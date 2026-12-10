"""Artifact access for the blind verifier: PDF text layer + PNG pixels, nothing else.

An :class:`Artifact` exposes text *lines* (rebuilt from PDF spans by baseline and proximity, in
PDF points) and the grayscale raster (pixels). Coordinates convert with ``px = pt * dpi / 72``.
If only a raster is supplied, an optional OCR engine (rapidocr-onnxruntime) provides the text
lines; without it the verifier still runs pixel checks and reports text checks as not evaluable.

The text layer is never trusted on its own: every character is confirmed on the pixels
(:func:`_confirm_print`). The raster is compared with the same artwork rendered WITHOUT its text
layer; a character whose box shows no change is not printed - covered by a box, set in white,
invisible (render mode 3) or outside the print. Such text is removed from the evidence (a required
statement that is not printed is missing) and listed in ``Artifact.hidden`` for LS-001 6.4.
"""
from __future__ import annotations

import hashlib
import io
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import fitz
import numpy as np
from PIL import Image

from . import config as C

PRINT_DIFF = 60          # grey-level change (0-255) that counts as print: raster vs artwork without its text layer
MIN_PRINT_PX = 2         # changed pixels a printed character needs at 300 dpi (measured: letters >= 26, dots >= 4)

_NORMALISE = {"­": "-", " ": " ", "‑": "-", "　": " ", "ꞏ": "·"}


def norm(text: str) -> str:
    """Normalise extracted text (soft hyphen, NBSP, full-width forms -> NFKC)."""
    for a, b in _NORMALISE.items():
        text = text.replace(a, b)
    return unicodedata.normalize("NFKC", text)


@dataclass
class Span:
    text: str
    bbox: tuple[float, float, float, float]      # PDF points
    size: float
    font: str
    origin: tuple[float, float]
    color: int = 0                               # sRGB fill colour from the PDF (0 = black)
    alpha: int = 255                             # 0 = invisible text (render mode 3)
    chars: list = field(default_factory=list)    # [(character, bbox_pt)] as stored in the PDF (before NFKC)


@dataclass
class Line:
    text: str
    bbox: tuple[float, float, float, float]
    spans: list[Span] = field(default_factory=list)

    @property
    def size(self) -> float:
        return max(s.size for s in self.spans) if self.spans else 0.0


@dataclass
class Artifact:
    pdf_path: str | None
    png_path: str | None
    page_w: float                 # points
    page_h: float
    gray: np.ndarray              # uint8, H x W
    dpi: float
    spans: list[Span]
    lines: list[Line]
    text_source: str              # pdf | ocr | none
    notes: list[str] = field(default_factory=list)
    pdf_bytes: bytes | None = None
    pdf_sha256: str | None = None
    png_sha256: str | None = None
    hidden: list = field(default_factory=list)  # text in the PDF that is NOT printed: {text, bbox, reason}

    @property
    def k(self) -> float:
        """Pixels per point."""
        return self.dpi / 72.0

    def to_px(self, bbox) -> tuple[int, int, int, int]:
        k = self.k
        return (int(bbox[0] * k), int(bbox[1] * k), int(np.ceil(bbox[2] * k)), int(np.ceil(bbox[3] * k)))

    def to_pt(self, bbox) -> tuple[float, float, float, float]:
        k = self.k
        return (bbox[0] / k, bbox[1] / k, bbox[2] / k, bbox[3] / k)

    def full_text(self) -> str:
        return "\n".join(ln.text for ln in self.lines)

    def graphics(self) -> np.ndarray | None:
        """Raster of the artifact's *non-text* print (text removed by redacting the PDF's own
        text layer). Used to find graphics that intrude into text. ``None`` without a PDF."""
        if not self.pdf_path and not self.pdf_bytes:
            return None
        if "_graphics" not in self.__dict__:
            doc = fitz.open(stream=self.pdf_bytes, filetype="pdf") if self.pdf_bytes else fitz.open(self.pdf_path)
            page = doc[0]
            for sp in self.spans:
                page.add_redact_annot(fitz.Rect(sp.bbox), fill=None, cross_out=False)
            page.apply_redactions(images=0, graphics=0, text=0)
            pix = page.get_pixmap(matrix=fitz.Matrix(self.k, self.k), colorspace=fitz.csGRAY, alpha=False)
            g = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width).copy()
            doc.close()
            self._graphics = g
        return self._graphics


def _group_lines(spans: list[Span]) -> list[Line]:
    """Group spans that share a baseline and are horizontally close into visual lines."""
    lines: list[Line] = []
    for sp in sorted(spans, key=lambda s: (round(s.origin[1], 1), s.bbox[0])):
        placed = False
        for ln in lines:
            last = ln.spans[-1]
            if (abs(last.origin[1] - sp.origin[1]) < 0.35 * max(last.size, sp.size)
                    and -0.5 <= sp.bbox[0] - last.bbox[2] < 1.2 * max(last.size, sp.size)):
                ln.spans.append(sp)
                gap = sp.bbox[0] - last.bbox[2]
                ln.text += (" " if gap > 0.15 * sp.size and not ln.text.endswith(" ") else "") + sp.text
                ln.bbox = (min(ln.bbox[0], sp.bbox[0]), min(ln.bbox[1], sp.bbox[1]),
                           max(ln.bbox[2], sp.bbox[2]), max(ln.bbox[3], sp.bbox[3]))
                placed = True
                break
        if not placed:
            lines.append(Line(sp.text, sp.bbox, [sp]))
    lines.sort(key=lambda l: (l.bbox[1], l.bbox[0]))
    return lines


def _pdf_spans(page: fitz.Page) -> list[Span]:
    """Spans with bboxes tightened to their visible characters (MuPDF may synthesise spaces)."""
    out = []
    d = page.get_text("rawdict", flags=fitz.TEXT_PRESERVE_WHITESPACE)
    for b in d["blocks"]:
        for ln in b.get("lines", []):
            for s in ln["spans"]:
                chars = [c for c in s["chars"] if not c["c"].isspace()]
                if not chars:
                    continue
                out.append(_span(s["chars"], s, (s["bbox"][1], s["bbox"][3])))
    return out


def _span(chars: list[dict], s: dict, ys: tuple[float, float]) -> Span:
    ink = [c for c in chars if not c["c"].isspace()]
    t = norm("".join(c["c"] for c in chars)).strip()
    bb = (min(c["bbox"][0] for c in ink), ys[0], max(c["bbox"][2] for c in ink), ys[1])
    return Span(t, bb, float(s["size"]), s["font"], (ink[0]["origin"][0], s["origin"][1]), int(s.get("color", 0)),
                int(s.get("alpha", 255)), [{"c": c["c"], "bbox": tuple(c["bbox"]), "origin": tuple(c["origin"])}
                                           for c in chars])


def _hidden_reason(sp: Span) -> str:
    rgb = ((sp.color >> 16) & 255, (sp.color >> 8) & 255, sp.color & 255)
    if sp.alpha == 0:
        return "invisible text (render mode 3 / transparent)"
    if min(rgb) >= 230:
        return "white or near-white text"
    return "covered — no print in its area"


def _confirm_print(art: "Artifact") -> None:
    """Keep only characters that are printed. Compares the raster with the artwork re-rendered without its text
    layer (:meth:`Artifact.graphics`): a printed character changes its own box (black on white, or white on a dark
    background); a covered, white or invisible one does not. Hidden runs go to ``art.hidden``; the evidence
    (spans and lines) is rebuilt from the printed characters only."""
    g = art.graphics()
    if g is None or not art.spans:
        return
    h, w = min(g.shape[0], art.gray.shape[0]), min(g.shape[1], art.gray.shape[1])
    diff = (np.abs(art.gray[:h, :w].astype(np.int16) - g[:h, :w].astype(np.int16)) > PRINT_DIFF).astype(np.int32)
    ii = np.zeros((h + 1, w + 1), np.int64)
    ii[1:, 1:] = diff.cumsum(0).cumsum(1)
    k = art.k

    def printed(bb) -> bool:
        x0, y0 = max(0, int(bb[0] * k)), max(0, int(bb[1] * k))
        x1, y1 = min(w, int(np.ceil(bb[2] * k))), min(h, int(np.ceil(bb[3] * k)))
        if x1 <= x0 or y1 <= y0:
            return False
        return int(ii[y1, x1] - ii[y0, x1] - ii[y1, x0] + ii[y0, x0]) >= MIN_PRINT_PX

    spans, hidden = [], []
    for sp in art.spans:
        ys = (sp.bbox[1], sp.bbox[3])
        runs: list[tuple[bool, list[dict]]] = []
        for c in sp.chars:
            vis = True if c["c"].isspace() else printed(c["bbox"])
            if c["c"].isspace() and runs:
                vis = runs[-1][0]                      # a space belongs to the run it is in
            if runs and runs[-1][0] == vis:
                runs[-1][1].append(c)
            else:
                runs.append((vis, [c]))
        style = {"size": sp.size, "font": sp.font, "origin": sp.origin, "color": sp.color, "alpha": sp.alpha}
        for vis, chars in runs:
            if not any(not c["c"].isspace() for c in chars):
                continue
            part = _span(chars, style, ys)
            if vis:
                spans.append(part)
            else:
                hidden.append({"text": part.text, "bbox": part.bbox, "reason": _hidden_reason(sp), "in_span": sp.text})
    if hidden:
        art.hidden = hidden
        art.spans = spans
        art.lines = _group_lines(spans)
        k = len(hidden)
        art.notes.append(f"{k} text {'item' if k == 1 else 'items'} in the PDF text layer {'is' if k == 1 else 'are'} "
                         "not printed")


def _ocr_spans(gray: np.ndarray, dpi: float) -> tuple[list[Span], str]:
    try:
        from rapidocr_onnxruntime import RapidOCR  # optional dependency
    except Exception:  # noqa: BLE001
        return [], "none"
    eng = RapidOCR()
    res, _ = eng(gray)
    k = dpi / 72.0
    out = []
    for box, text, conf in res or []:
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        bb = (min(xs) / k, min(ys) / k, max(xs) / k, max(ys) / k)
        h = bb[3] - bb[1]
        out.append(Span(norm(text), bb, h / 1.15, "ocr", (bb[0], bb[3] - 0.2 * h)))
    return out, "ocr"


def load(pdf_path: str | Path | None = None, png_path: str | Path | None = None,
         dpi: float = C.RASTER_DPI) -> Artifact:
    """Load an artifact from a PDF and/or a PNG. With only a PDF, the raster is rendered from it."""
    pdf = Path(pdf_path).read_bytes() if pdf_path else None
    png = Path(png_path).read_bytes() if png_path else None
    return load_bytes(pdf, png, dpi, pdf_path, png_path)


def load_bytes(pdf: bytes | None = None, png: bytes | None = None, dpi: float = C.RASTER_DPI,
               pdf_path: str | Path | None = None, png_path: str | Path | None = None) -> Artifact:
    """Load an artifact from in-memory PDF / PNG bytes (still artifact-only: no spec, no BOM)."""
    notes = []
    spans: list[Span] = []
    page_w = page_h = None
    text_source = "none"
    if pdf:
        doc = fitz.open(stream=pdf, filetype="pdf")
        page = doc[0]
        page_w, page_h = page.rect.width, page.rect.height
        spans = _pdf_spans(page)
        text_source = "pdf"
        if not png:
            pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY, alpha=False)
            gray = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width).copy()
            notes.append("raster rendered from PDF")
        doc.close()
    if png:
        img = Image.open(io.BytesIO(png))
        file_dpi = img.info.get("dpi", (None,))[0]
        gray = np.asarray(img.convert("L")).copy()
        if page_w:
            dpi = gray.shape[1] / page_w * 72.0
        elif file_dpi:
            dpi = float(file_dpi)
        page_w = page_w or gray.shape[1] / dpi * 72.0
        page_h = page_h or gray.shape[0] / dpi * 72.0
        if not spans:
            spans, text_source = _ocr_spans(gray, dpi)
            notes.append("text from OCR" if spans else "no text layer and no OCR engine — text checks limited")
    if page_w is None:
        raise ValueError("artifact needs a PDF or a PNG")
    art = Artifact(str(pdf_path) if pdf_path else None, str(png_path) if png_path else None, page_w, page_h,
                   gray, float(dpi), spans, _group_lines(spans), text_source, notes, pdf,
                   hashlib.sha256(pdf).hexdigest() if pdf else None,
                   hashlib.sha256(png).hexdigest() if png else None)
    if text_source == "pdf":
        art.graphics()                                  # text-free render, from ALL text-layer spans
        _confirm_print(art)
    return art
