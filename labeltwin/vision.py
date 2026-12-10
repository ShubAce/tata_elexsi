"""Pixel-level analysis for the blind verifier: barcodes, symbols, quiet zones, print geometry.

Symbol recognition works on the raster only: text (from the artifact's own text layer or OCR)
and decoded barcodes are masked out, remaining ink is grouped into blobs (dilation 0.45 mm) and
each blob is compared with every library glyph resized to the blob (normalised cross-correlation).
Version families (EC REP vs EU REP) are separated by comparing only the pixels in which the
two library glyphs differ. Templates come from the symbol library (master data), never from
the label's own spec.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np

from . import config as C
from . import symbols, udi
from .artifact import Artifact

INK = 140                      # gray level below which a pixel counts as ink
FAMILIES = {"ec_rep": "rep", "eu_rep": "rep"}
MATCH_MIN = 0.55


@dataclass
class SymbolHit:
    glyph: str
    bbox_px: tuple[int, int, int, int]
    score: float
    runner_up: str | None
    runner_score: float
    family_margin: float | None = None

    def bbox_pt(self, art: Artifact):
        return art.to_pt(self.bbox_px)


@dataclass
class BarcodeGeom:
    decoded: udi.Decoded
    bbox_px: tuple[int, int, int, int]
    modules: tuple[int, int] | None          # (cols, rows) for 2D, (modules, 1) for linear
    x_px: float | None                       # module width in pixels
    kind: str                                # GS1_DATAMATRIX | GS1_128 | OTHER


def decode_barcodes(art: Artifact) -> list[BarcodeGeom]:
    out = []
    for d in udi.decode(art.gray):
        x0, y0, x1, y1 = (int(round(v)) for v in d.bbox)
        fmt = d.format.replace(" ", "").lower()
        kind = ("GS1_DATAMATRIX" if fmt == "datamatrix" and d.symbology_identifier == "]d2" else
                "GS1_128" if fmt == "code128" and d.symbology_identifier == "]C1" else
                "DATAMATRIX" if fmt == "datamatrix" else "CODE128" if fmt == "code128" else "OTHER")
        modules, xpx = None, None
        if fmt == "datamatrix" and d.version and "x" in d.version:
            r, c = (int(v) for v in d.version.split("x"))
            modules = (c, r)
            xpx = (x1 - x0 + 1) / c
        elif fmt == "code128":
            x0, x1 = _linear_extent(art.gray, d)
            try:  # re-encode the *decoded* data to learn its module count
                n = len(udi.encode_modules("GS1_128", d.elements, nocheck=True)) if d.elements else None
            except Exception:  # noqa: BLE001
                n = None
            if n:
                modules, xpx = (n, 1), (x1 - x0) / n
            y0, y1 = _linear_vertical_extent(art.gray, x0, x1, (y0 + y1) // 2)
        out.append(BarcodeGeom(d, (x0, y0, x1, y1), modules, xpx, kind))
    return out


def _linear_extent(gray: np.ndarray, d: udi.Decoded) -> tuple[int, int]:
    y = int(round(sum(c[1] for c in d.corners) / 4))
    row = gray[y] < INK
    x0, x1 = int(d.bbox[0]), int(d.bbox[2])
    xs = np.where(row[max(0, x0 - 40):min(len(row), x1 + 40)])[0]
    if len(xs):
        return max(0, x0 - 40) + int(xs[0]), max(0, x0 - 40) + int(xs[-1]) + 1
    return x0, x1


def _linear_vertical_extent(gray: np.ndarray, x0: int, x1: int, ymid: int) -> tuple[int, int]:
    col_ink = (gray[:, x0:x1] < INK).mean(axis=1)
    y0 = ymid
    while y0 > 0 and col_ink[y0 - 1] > 0.2:
        y0 -= 1
    y1 = ymid
    while y1 < len(col_ink) - 1 and col_ink[y1 + 1] > 0.2:
        y1 += 1
    return y0, y1 + 1


def quiet_zone(art: Artifact, bc: BarcodeGeom) -> dict:
    """Clear (ink-free) distance around the symbol, in modules, on each side."""
    if not bc.x_px:
        return {"evaluable": False}
    ink = art.gray < INK
    x0, y0, x1, y1 = bc.bbox_px
    H, W = ink.shape
    reach = int(bc.x_px * 14)

    def clear(side: str) -> float:
        for k in range(1, reach + 1):
            if side == "left":
                xs = x0 - k
                if xs < 0:
                    return k - 1
                hit = ink[y0:y1, xs].any()
            elif side == "right":
                xs = x1 - 1 + k
                if xs >= W:
                    return k - 1
                hit = ink[y0:y1, xs].any()
            elif side == "top":
                ys = y0 - k
                if ys < 0:
                    return k - 1
                hit = ink[ys, x0:x1].any()
            else:
                ys = y1 - 1 + k
                if ys >= H:
                    return k - 1
                hit = ink[ys, x0:x1].any()
            if hit:
                return k - 1
        return reach

    sides = ("left", "right") if "128" in bc.kind else ("left", "right", "top", "bottom")
    res = {s: round(clear(s) / bc.x_px, 2) for s in sides}
    return {"evaluable": True, "modules": res, "x_mm": round(bc.x_px / art.k / C.MM, 3)}


# ----------------------------------------------------------------------------- symbols
@lru_cache(maxsize=64)
def _template(gid: str) -> np.ndarray:
    return symbols.template(gid, 200).astype(np.float32)


def _resize(t: np.ndarray, w: int, h: int) -> np.ndarray:
    return cv2.resize(t, (max(w, 1), max(h, 1)), interpolation=cv2.INTER_AREA)


def _ncc(cand: np.ndarray, tmpl: np.ndarray) -> float:
    pad = cv2.copyMakeBorder(cand, 3, 3, 3, 3, cv2.BORDER_CONSTANT, value=255.0)
    if tmpl.std() < 1e-3 or cand.std() < 1e-3:
        return 0.0
    return float(cv2.matchTemplate(pad, tmpl, cv2.TM_CCOEFF_NORMED).max())


def _family_margin(cand: np.ndarray, a: str, b: str) -> float:
    """Positive if ``cand`` agrees with glyph ``a`` more than ``b`` on the pixels where they differ."""
    h, w = cand.shape
    ta, tb = _resize(_template(a), w, h), _resize(_template(b), w, h)
    diff = np.abs(ta - tb) > 60
    if diff.sum() < 5:
        return 0.0
    da = np.abs(cand - ta)[diff].mean()
    db = np.abs(cand - tb)[diff].mean()
    return float((db - da) / 255.0)


def text_mask(art: Artifact) -> np.ndarray:
    mask = np.zeros(art.gray.shape, np.uint8)
    for sp in art.spans:
        x0, y0, x1, y1 = art.to_px(sp.bbox)
        cv2.rectangle(mask, (x0 - 1, y0 - 1), (x1 + 1, y1 + 1), 255, -1)
    return mask


def rule_mask(ink: np.ndarray, k: float) -> np.ndarray:
    """Long horizontal / vertical rules (>= 30 mm) - layout separators, not symbols."""
    n = int(30 * C.MM * k)
    horiz = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (n, 1)))
    vert = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, n)))
    return cv2.dilate(horiz | vert, np.ones((3, 3), np.uint8))


def detect_symbols(art: Artifact, barcodes: list[BarcodeGeom]) -> list[SymbolHit]:
    ink = (art.gray < INK).astype(np.uint8) * 255
    ink[text_mask(art) > 0] = 0
    ink[rule_mask(ink, art.k) > 0] = 0
    for bc in barcodes:
        x0, y0, x1, y1 = bc.bbox_px
        q = int((bc.x_px or 4) * (2 if "128" not in bc.kind else 3))
        ink[max(0, y0 - q):y1 + q, max(0, x0 - q):x1 + q] = 0
    r = max(2, int(round(0.45 * C.MM * art.k)))
    grouped = cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    n, _, stats, _ = cv2.connectedComponentsWithStats(grouped, connectivity=8)
    mm = C.MM * art.k
    hits = []
    for i in range(1, n):
        x, y, w, h, _a = stats[i]
        sub = ink[y:y + h, x:x + w]
        ys, xs = np.where(sub > 0)
        if len(xs) == 0:
            continue
        bx0, by0, bx1, by1 = x + xs.min(), y + ys.min(), x + xs.max() + 1, y + ys.max() + 1
        bw, bh = bx1 - bx0, by1 - by0
        if not (2.4 * mm <= bh <= 14 * mm and 2.0 * mm <= bw <= 40 * mm):
            continue
        cand = art.gray[by0:by1, bx0:bx1].astype(np.float32)
        cand[ink[by0:by1, bx0:bx1] == 0] = 255.0          # ignore masked text inside the box
        aspect = bw / bh
        scores = []
        for gid in symbols.GLYPHS:
            t = _template(gid)
            ta = t.shape[1] / t.shape[0]
            if abs(math.log(aspect / ta)) > 0.28:
                continue
            scores.append((_ncc(cand, _resize(t, bw, bh)), gid))
        if not scores:
            continue
        scores.sort(reverse=True)
        best_s, best = scores[0]
        if best_s < MATCH_MIN:
            continue
        ru_s, ru = (scores[1] if len(scores) > 1 else (0.0, None))
        fam_margin = None
        if best in FAMILIES:
            other = [g for g, f in FAMILIES.items() if f == FAMILIES[best] and g != best][0]
            fam_margin = _family_margin(cand, best, other)
            if fam_margin < 0:            # the difference pixels favour the sibling glyph
                best, ru, fam_margin = other, best, -fam_margin
        hits.append(SymbolHit(best, (int(bx0), int(by0), int(bx1), int(by1)), round(best_s, 3), ru,
                              round(ru_s, 3), None if fam_margin is None else round(fam_margin, 3)))
    hits.sort(key=lambda h: (h.bbox_px[1], h.bbox_px[0]))
    return hits


# ----------------------------------------------------------------------------- geometry
def ink_near_edges(art: Artifact, margin_mm: float) -> list[tuple[int, int, int, int]]:
    """Bounding boxes of ink components that enter the edge band of width ``margin_mm``."""
    ink = (art.gray < INK).astype(np.uint8)
    m = int(round(margin_mm * C.MM * art.k))
    band = np.zeros_like(ink)
    band[:m, :] = band[-m:, :] = 1
    band[:, :m] = band[:, -m:] = 1
    hit = ink & band
    if not hit.any():
        return []
    n, _, stats, _ = cv2.connectedComponentsWithStats(hit, connectivity=8)
    return [(int(x), int(y), int(x + w), int(y + h)) for x, y, w, h, a in stats[1:] if a >= 3]
