"""Vector glyph outlines (fontTools) drawn as PDF paths with PyMuPDF.

Letters *inside* symbols (LOT, REF, EC REP, STERILE EO, MD, UDI ...) are artwork, not text:
they are drawn as filled outlines so that they never appear in the PDF text layer. The blind
verifier therefore has to recognise symbols visually, exactly as it would for scanned artwork.
"""
from __future__ import annotations

from functools import lru_cache

import fitz
from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont

from . import config as C


@lru_cache(maxsize=4)
def _font(key: str) -> TTFont:
    return TTFont(str(C.FONTS[key]), lazy=True)


def _metrics(key: str) -> tuple[int, int]:
    f = _font(key)
    upm = f["head"].unitsPerEm
    cap = getattr(f["OS/2"], "sCapHeight", 0) or int(upm * 0.716)
    return upm, cap


def text_advance(text: str, key: str = "bold") -> float:
    """Advance width of ``text`` in font units divided by cap height (cap height = 1.0)."""
    f = _font(key)
    cmap, hmtx = f.getBestCmap(), f["hmtx"]
    _, cap = _metrics(key)
    return sum(hmtx[cmap.get(ord(ch), cmap.get(ord("?")))][0] for ch in text) / cap


class _ShapePen(BasePen):
    """Pen that appends PDF path operators to a PyMuPDF Shape (page coordinates, y down)."""

    def __init__(self, glyphset, shape: fitz.Shape, x0: float, baseline: float, scale: float):
        super().__init__(glyphset)
        self.shape, self.x0, self.base, self.s = shape, x0, baseline, scale

    def _pt(self, p):
        return fitz.Point(self.x0 + p[0] * self.s, self.base - p[1] * self.s)

    def _emit(self, pts, op):
        coords = []
        for p in pts:
            q = self._pt(p) * self.shape.ipctm
            coords.append(f"{q.x:.3f} {q.y:.3f}")
        self.shape.draw_cont += " ".join(coords) + f" {op}\n"

    def _moveTo(self, p):
        self._emit([p], "m")

    def _lineTo(self, p):
        self._emit([p], "l")

    def _curveToOne(self, p1, p2, p3):
        self._emit([p1, p2, p3], "c")

    def _qCurveToOne(self, p1, p2):
        p0 = self._getCurrentPoint()
        c1 = (p0[0] + 2.0 / 3.0 * (p1[0] - p0[0]), p0[1] + 2.0 / 3.0 * (p1[1] - p0[1]))
        c2 = (p2[0] + 2.0 / 3.0 * (p1[0] - p2[0]), p2[1] + 2.0 / 3.0 * (p1[1] - p2[1]))
        self._curveToOne(c1, c2, p2)

    def _closePath(self):
        self.shape.draw_cont += "h\n"


def draw_text_outline(shape: fitz.Shape, text: str, x: float, baseline: float, cap_height: float,
                      key: str = "bold", tracking: float = 0.0) -> float:
    """Draw ``text`` as filled outlines with the given cap height (points). Returns the width drawn."""
    f = _font(key)
    gs = f.getGlyphSet()
    cmap, hmtx = f.getBestCmap(), f["hmtx"]
    _, cap = _metrics(key)
    s = cap_height / cap
    cur = x
    for ch in text:
        gname = cmap.get(ord(ch))
        if gname is None:
            continue
        if ch != " ":
            gs[gname].draw(_ShapePen(gs, shape, cur, baseline, s))
        cur += hmtx[gname][0] * s + tracking * cap_height
    shape.updateRect(fitz.Rect(x, baseline - cap_height, cur, baseline))
    shape.finish(color=None, fill=(0,), closePath=False)
    return cur - x


def text_width(text: str, cap_height: float, key: str = "bold", tracking: float = 0.0) -> float:
    return text_advance(text, key) * cap_height + tracking * cap_height * len(text)


def draw_text_centered(shape: fitz.Shape, text: str, cx: float, cy: float, cap_height: float,
                       key: str = "bold", max_width: float | None = None, tracking: float = 0.0) -> None:
    """Draw outlined text centred on (cx, cy); shrinks the cap height to fit ``max_width``."""
    w = text_width(text, cap_height, key, tracking)
    if max_width and w > max_width:
        cap_height *= max_width / w
        w = max_width
    draw_text_outline(shape, text, cx - w / 2.0, cy + cap_height / 2.0, cap_height, key, tracking)
