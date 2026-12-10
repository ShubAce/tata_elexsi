"""Typesetting primitives: fonts, text measurement, line wrapping (Latin + Japanese), items.

``Ctx`` binds the template styles to one global typographic scale ``s`` in [0, 1]; every style
interpolates between its minimum and maximum font size.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

import fitz

from . import config as C

INF = float("inf")


class LayoutError(Exception):
    """Content cannot be laid out within the template limits."""


@dataclass
class Item:
    kind: str                      # text | glyph | dm | bars | rule
    rect: tuple[float, float, float, float]
    slot: str
    data: dict = field(default_factory=dict)


@lru_cache(maxsize=8)
def font(key: str) -> fitz.Font:
    return fitz.Font(fontfile=str(C.FONTS[key]))


def _is_cjk(ch: str) -> bool:
    o = ord(ch)
    return 0x3000 <= o <= 0x9FFF or 0xFF00 <= o <= 0xFFEF


_NO_LINE_START = set("、。，．・：；）」』】〕！？ー々ゃゅょっャュョッ）")


def _tokens(text: str) -> list[str]:
    """Latin: words with their trailing space; CJK: single characters (ASCII runs kept)."""
    if not any(_is_cjk(c) for c in text):
        words = text.split(" ")
        return [w + (" " if i < len(words) - 1 else "") for i, w in enumerate(words)]
    out, run = [], ""
    for ch in text:
        if _is_cjk(ch):
            if run:
                out.append(run)
                run = ""
            out.append(ch)
        else:
            run += ch
            if ch == " ":
                out.append(run)
                run = ""
    if run:
        out.append(run)
    return out


class Ctx:
    """Typography context at scale ``s``."""

    def __init__(self, tpl: dict, s: float):
        self.tpl, self.s = tpl, s
        self.styles = tpl["styles"]

    def size(self, style: str) -> float:
        lo, hi = self.styles[style]["size"]
        return lo + (hi - lo) * self.s

    def fkey(self, style: str) -> str:
        return self.styles[style]["font"]

    def mm(self, rng) -> float:
        if isinstance(rng, (int, float)):
            return rng * C.MM
        return (rng[0] + (rng[1] - rng[0]) * self.s) * C.MM

    def lh(self, style: str) -> float:
        return self.size(style) * self.styles[style].get("leading", 1.2)

    def tw(self, text: str, style: str) -> float:
        return font(self.fkey(style)).text_length(text, fontsize=self.size(style))

    def wrap(self, text: str, style: str, width: float) -> list[str] | None:
        """Greedy wrap; ``None`` if a single token is wider than ``width``."""
        lines, cur = [], ""
        for tok in _tokens(text):
            trial = cur + tok
            if self.tw(trial.rstrip(), style) <= width + 1e-6:
                cur = trial
                continue
            if not cur:
                return None
            if tok and tok[0] in _NO_LINE_START and len(cur) > 1:  # kinsoku: carry last char down
                lines.append(cur[:-1].rstrip())
                cur = cur[-1] + tok
            else:
                lines.append(cur.rstrip())
                cur = tok.lstrip()
            if self.tw(cur.rstrip(), style) > width + 1e-6:
                return None
        if cur.strip():
            lines.append(cur.rstrip())
        return lines

    def text_item(self, slot: str, text: str, style: str, x: float, top: float, lh: float) -> Item:
        f, sz = font(self.fkey(style)), self.size(style)
        asc, desc = f.ascender, f.descender
        base = top + (lh - (asc - desc) * sz) / 2 + asc * sz
        w = f.text_length(text, fontsize=sz)
        return Item("text", (x, base - asc * sz, x + w, base - desc * sz), slot,
                    {"text": text, "font": self.fkey(style), "size": round(sz, 3), "x": x, "baseline": base})


def _ax(align: str, x: float, w: float, inner: float) -> float:
    return x + (w - inner if align == "right" else (w - inner) / 2 if align == "center" else 0.0)


