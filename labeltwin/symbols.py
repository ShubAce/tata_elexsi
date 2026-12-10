"""Symbol library - simplified vector renderings of ISO 15223-1 symbols and the CE marking.

ILLUSTRATIVE renderings only; production uses licensed ISO artwork. Each glyph is drawn in a
box of height 1 and width ``aspect`` (unit coordinates, y down) and scaled to the target rect.
Letters inside symbols are vector outlines (see :mod:`labeltwin.vecfont`), never PDF text.

The same drawing code produces (a) the label artwork and (b) the reference templates the blind
verifier matches against - the symbol library is master data both sides may use.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

import fitz
import numpy as np

from . import vecfont

BLACK = (0,)
LW = 0.075  # default stroke width relative to symbol height


class Painter:
    """Draws unit-coordinate primitives into a PyMuPDF Shape inside ``rect``."""

    def __init__(self, shape: fitz.Shape, rect: fitz.Rect):
        self.s, self.r, self.h = shape, rect, rect.height

    def P(self, u: float, v: float) -> fitz.Point:
        return fitz.Point(self.r.x0 + u * self.h, self.r.y0 + v * self.h)

    def poly(self, pts, fill=True, stroke: float | None = None, close=True, join=0):
        self.s.draw_polyline([self.P(*p) for p in pts])
        self.s.finish(color=BLACK if stroke else None, fill=BLACK if fill else None,
                      width=(stroke or 0) * self.h, closePath=close, lineJoin=join)

    def box(self, u0, v0, u1, v1, stroke: float | None = LW, fill=False):
        half = (stroke or 0) / 2
        self.s.draw_rect(fitz.Rect(self.P(u0 + half, v0 + half), self.P(u1 - half, v1 - half)))
        self.s.finish(color=BLACK if stroke else None, fill=BLACK if fill else None, width=(stroke or 0) * self.h)

    def circle(self, cu, cv, rad, stroke: float | None = LW, fill=False):
        self.s.draw_circle(self.P(cu, cv), rad * self.h)
        self.s.finish(color=BLACK if stroke else None, fill=BLACK if fill else None, width=(stroke or 0) * self.h)

    def line(self, a, b, w=LW, cap=0):
        self.s.draw_line(self.P(*a), self.P(*b))
        self.s.finish(color=BLACK, width=w * self.h, lineCap=cap)

    def text(self, txt, cu, cv, cap, max_w=None, key="bold"):
        p = self.P(cu, cv)
        vecfont.draw_text_centered(self.s, txt, p.x, p.y, cap * self.h, key,
                                   max_width=max_w * self.h if max_w else None)

    def ring_segment(self, cu, cv, r_out, r_in, a0, a1, n=48):
        """Filled annulus segment between angles a0..a1 (degrees, counter-clockwise, y up)."""
        outer = [(cu + r_out * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
                  cv - r_out * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]
        inner = [(cu + r_in * math.cos(math.radians(a1 - (a1 - a0) * i / n)),
                  cv - r_in * math.sin(math.radians(a1 - (a1 - a0) * i / n))) for i in range(n + 1)]
        self.poly(outer + inner, fill=True)


# ----------------------------------------------------------------------------- glyph designs
def _boxed(*cells: tuple[str, float], cap=0.44):
    """Rectangle with one or more text cells separated by vertical rules (REF, LOT, EC|REP ...)."""
    def draw(p: Painter, a: float):
        p.box(0, 0, a, 1, stroke=0.065)
        total = sum(w for _, w in cells)
        x = 0.0
        for i, (txt, w) in enumerate(cells):
            cw = a * w / total
            if i > 0:
                p.line((x, 0.0), (x, 1.0), 0.065)
            p.text(txt, x + cw / 2, 0.5, cap, max_w=cw - 0.3)
            x += cw
    return draw


_FACTORY = [(0.10, 0.94), (0.10, 0.50), (0.30, 0.31), (0.30, 0.50), (0.50, 0.31), (0.50, 0.50),
            (0.70, 0.31), (0.70, 0.08), (0.88, 0.08), (0.88, 0.94)]


def _manufacturer(p: Painter, a: float):
    p.poly(_FACTORY, fill=True)


def _date_of_manufacture(p: Painter, a: float):
    p.poly(_FACTORY, fill=False, stroke=0.07, join=0)


def _use_by(p: Painter, a: float):
    c = a / 2
    p.box(0.04, 0.03, a - 0.04, 0.11, stroke=None, fill=True)
    p.box(0.04, 0.89, a - 0.04, 0.97, stroke=None, fill=True)
    p.poly([(0.11, 0.11), (a - 0.11, 0.11), (c + 0.035, 0.5), (a - 0.11, 0.89), (0.11, 0.89), (c - 0.035, 0.5)],
           fill=False, stroke=0.065, join=1)
    p.poly([(0.19, 0.89), (a - 0.19, 0.89), (c, 0.66)], fill=True)          # sand (bottom)
    p.poly([(c - 0.13, 0.26), (c + 0.13, 0.26), (c, 0.40)], fill=True)        # sand (top, running out)


def _prohibition(p: Painter, a: float):
    c = a / 2
    p.circle(c, 0.5, 0.455, stroke=0.075)
    d = 0.455 * math.cos(math.radians(45))
    p.line((c - d, 0.5 - d), (c + d, 0.5 + d), 0.075)


def _do_not_reuse(p: Painter, a: float):
    p.text("2", a / 2, 0.5, 0.52, key="bold")
    _prohibition(p, a)


def _do_not_resterilize(p: Painter, a: float):
    c = a / 2
    p.box(c - 0.36, 0.37, c + 0.36, 0.63, stroke=0.045)
    p.text("STERILE", c, 0.5, 0.12, max_w=0.6)
    _prohibition(p, a)


def _package_damaged(p: Painter, a: float):
    c = a / 2
    # parcel with its top-right corner torn away (jagged edge)
    p.poly([(c - 0.25, 0.35), (c + 0.02, 0.35), (c + 0.07, 0.43), (c + 0.12, 0.37), (c + 0.17, 0.46),
            (c + 0.25, 0.42), (c + 0.25, 0.68), (c - 0.25, 0.68)], fill=False, stroke=0.055, join=1)
    p.line((c - 0.25, 0.47), (c + 0.12, 0.47), 0.04)
    _prohibition(p, a)


def _keep_away_from_sunlight(p: Painter, a: float):
    c = a / 2
    p.circle(c, 0.66, 0.13, stroke=None, fill=True)
    for ang in (180, 210, 240, 270, 300, 330, 0):
        ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        p.line((c + 0.18 * ca, 0.66 - 0.18 * sa), (c + 0.29 * ca, 0.66 - 0.29 * sa), 0.06)
    for ang in (150, 30):
        ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        p.line((c + 0.18 * ca, 0.66 - 0.18 * sa), (c + 0.32 * ca, 0.66 - 0.32 * sa), 0.06)
    # protective cover above the sun (internal gaps kept below 0.1 h so the glyph reads as one shape)
    p.poly([(0.10, 0.60), (0.10, 0.17), (a - 0.10, 0.17), (a - 0.10, 0.60)], fill=False, stroke=0.07,
           close=False, join=0)


def _keep_dry(p: Painter, a: float):
    c = a / 2
    canopy = [(c + 0.40 * math.cos(math.radians(t)), 0.52 - 0.33 * math.sin(math.radians(t)))
              for t in range(0, 181, 6)]                       # right -> top -> left
    w = 0.8 / 3
    scallops = [(c - 0.40 + k * w + w * i / 12, 0.52 - 0.05 * math.sin(math.pi * i / 12))
                for k in range(3) for i in range(13)]          # left -> right, bulging upwards
    p.poly(canopy + scallops, fill=True)
    p.line((c, 0.50), (c, 0.82), 0.06)
    hook = [(c - 0.07 + 0.07 * math.cos(math.radians(t)), 0.82 + 0.07 * math.sin(math.radians(t)))
            for t in range(0, 181, 15)]
    p.poly(hook, fill=False, stroke=0.06, close=False, join=1)
    for du, dv in ((-0.27, 0.0), (0.0, -0.05), (0.27, 0.0)):  # rain drops
        p.poly([(c + du, 0.03 + dv + 0.05), (c + du - 0.045, 0.13 + dv + 0.04), (c + du + 0.045, 0.13 + dv + 0.04)],
               fill=True)
        p.circle(c + du, 0.135 + dv + 0.04, 0.045, stroke=None, fill=True)


def _consult_ifu(p: Painter, a: float):
    c = a / 2
    p.poly([(c, 0.27), (0.08, 0.18), (0.08, 0.80), (c, 0.89), (a - 0.08, 0.80), (a - 0.08, 0.18)],
           fill=False, stroke=0.07, join=1)
    p.line((c, 0.27), (c, 0.89), 0.06)
    p.circle(c + 0.21, 0.40, 0.055, stroke=None, fill=True)
    p.box(c + 0.175, 0.49, c + 0.245, 0.76, stroke=None, fill=True)


def _caution(p: Painter, a: float):
    c = a / 2
    p.poly([(c, 0.07), (a - 0.05, 0.93), (0.05, 0.93)], fill=False, stroke=0.085, join=1)
    p.poly([(c - 0.055, 0.36), (c + 0.055, 0.36), (c + 0.035, 0.69), (c - 0.035, 0.69)], fill=True)
    p.circle(c, 0.80, 0.055, stroke=None, fill=True)


def _sterile_barrier_single(p: Painter, a: float):
    """ISO 7000-3707 single sterile barrier system: one solid elliptical line (illustrative rendering)."""
    w = 0.07
    p.s.draw_oval(fitz.Rect(p.P(0.03 + w / 2, 0.04 + w / 2), p.P(a - 0.03 - w / 2, 0.96 - w / 2)))
    p.s.finish(color=BLACK, fill=None, width=w * p.h)


def _ce(p: Painter, a: float):
    r_out, r_in = 0.5, 0.38
    p.ring_segment(0.5, 0.5, r_out, r_in, 48, 312)
    ce = a - 0.5
    p.ring_segment(ce, 0.5, r_out, r_in, 48, 312)
    p.box(ce - r_in - 0.02, 0.445, ce + 0.30, 0.555, stroke=None, fill=True)


@dataclass(frozen=True)
class Glyph:
    gid: str
    aspect: float
    draw: Callable[[Painter, float], None]
    title: str


GLYPHS: dict[str, Glyph] = {g.gid: g for g in [
    Glyph("manufacturer", 1.0, _manufacturer, "Manufacturer"),
    Glyph("ec_rep", 2.45, _boxed(("EC", 1.0), ("REP", 1.3)), "Authorized representative (EC REP, ISO 15223-1:2021)"),
    Glyph("eu_rep", 2.45, _boxed(("EU", 1.0), ("REP", 1.3)), "Authorized representative (EU REP, ISO 15223-1 Amd 1:2025)"),
    Glyph("date_of_manufacture", 1.0, _date_of_manufacture, "Date of manufacture"),
    Glyph("use_by", 0.75, _use_by, "Use-by date"),
    Glyph("lot", 1.9, _boxed(("LOT", 1.0)), "Batch code"),
    Glyph("ref", 1.9, _boxed(("REF", 1.0)), "Catalogue number"),
    Glyph("sterile_eo", 2.8, _boxed(("STERILE", 2.1), ("EO", 1.0), cap=0.44), "Sterilized using ethylene oxide"),
    Glyph("sterile_barrier_single", 1.5, _sterile_barrier_single, "Single sterile barrier system"),
    Glyph("do_not_resterilize", 1.0, _do_not_resterilize, "Do not resterilize"),
    Glyph("package_damaged", 1.0, _package_damaged, "Do not use if package is damaged"),
    Glyph("keep_away_from_sunlight", 1.0, _keep_away_from_sunlight, "Keep away from sunlight"),
    Glyph("keep_dry", 1.0, _keep_dry, "Keep dry"),
    Glyph("do_not_reuse", 1.0, _do_not_reuse, "Do not re-use"),
    Glyph("consult_ifu", 1.0, _consult_ifu, "Consult instructions for use"),
    Glyph("caution", 1.1, _caution, "Caution"),
    Glyph("md", 1.45, _boxed(("MD", 1.0)), "Medical device"),
    Glyph("udi", 1.65, _boxed(("UDI", 1.0)), "Unique device identifier"),
    Glyph("ce", 1.68, _ce, "CE marking"),
]}


def aspect(gid: str) -> float:
    return GLYPHS[gid].aspect


def draw(shape: fitz.Shape, gid: str, rect: fitz.Rect) -> None:
    """Draw glyph ``gid`` scaled to the *height* of ``rect`` (left aligned)."""
    g = GLYPHS[gid]
    g.draw(Painter(shape, fitz.Rect(rect.x0, rect.y0, rect.x0 + g.aspect * rect.height, rect.y1)), g.aspect)


@lru_cache(maxsize=256)
def render(gid: str, height_px: int) -> np.ndarray:
    """Rasterise one glyph to a grayscale array of the given pixel height (white background)."""
    g = GLYPHS[gid]
    doc = fitz.open()
    page = doc.new_page(width=g.aspect * 72.0, height=72.0)
    shape = page.new_shape()
    draw(shape, gid, fitz.Rect(0, 0, g.aspect * 72.0, 72.0))
    shape.commit()
    pix = page.get_pixmap(dpi=height_px, colorspace=fitz.csGRAY, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).copy()
    doc.close()
    return arr


def template(gid: str, height_px: int = 160) -> np.ndarray:
    """Tightly cropped binary-ish template (uint8, 0 = ink) used by the verifier."""
    arr = render(gid, height_px)
    ys, xs = np.where(arr < 128)
    return arr[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
