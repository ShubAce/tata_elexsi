"""Placement of numbered callout badges on annotated label images (verification proofs).

A badge goes next to the box it refers to, at the candidate position that covers the least label ink,
does not cover another badge and avoids the other highlighted boxes - so a callout never hides the
text it points at (e.g. the "N" of a language tag).
"""
from __future__ import annotations

import numpy as np


def _hit(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def place(ink: np.ndarray, box, w: int, h: int, taken: list, others=(), pad: int = 4) -> tuple[int, int]:
    """Top-left corner for a ``w`` x ``h`` badge next to ``box`` (x0, y0, x1, y1, image pixels).
    ``ink`` is a boolean image (True = print); ``taken`` holds badge rectangles already placed."""
    x0, y0, x1, y1 = (int(v) for v in box)
    H, W = ink.shape
    cy = (y0 + y1) // 2 - h // 2
    cands = [(x0 - w - pad, y0 - h // 2), (x0, y0 - h - pad), (x1 - w, y0 - h - pad), (x1 + pad, y0 - h // 2),
             (x0 - w - pad, cy), (x1 + pad, cy), (x0, y1 + pad), (x1 - w, y1 + pad),
             (x0 - w - pad, y1 - h // 2), (x1 + pad, y1 - h // 2), (x0 - w - pad, y0 - h - pad), (x1 + pad, y0 - h - pad)]
    best = None
    for i, (cx, cyy) in enumerate(cands):
        cx = int(min(max(cx, 0), max(W - w, 0)))
        cyy = int(min(max(cyy, 0), max(H - h, 0)))
        r = (cx, cyy, cx + w, cyy + h)
        cost = float(ink[cyy:cyy + h, cx:cx + w].mean()) if w and h else 0.0
        cost += 0.003 * i
        if any(_hit(r, t) for t in taken):
            cost += 2.0
        if any(_hit(r, o) for o in others):
            cost += 0.6
        if _hit(r, (x0, y0, x1, y1)):
            cost += 0.3
        if best is None or cost < best[0]:
            best = (cost, cx, cyy)
    return best[1], best[2]
