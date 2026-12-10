"""Deterministic constraint-based auto-layout of a LabelSpec into positioned items.

A pack template (``templates/label_templates.yaml``) stacks *bands* vertically; a band holds
*columns* (fixed fraction, ``auto`` = natural width, ``fill`` = remaining width); a column stacks
*blocks* (the LabelSpec slots). Typography is driven by one global scale ``s`` in [0, 1]:
every style interpolates between its min and max font size (and every symbol between its min
and max height). The solver binary-searches the largest ``s`` at which every band, column and
block fits. Text never overflows: if nothing fits at ``s = 0`` (all minimum sizes) a
:class:`LayoutError` names the band/column that overflows. Barcodes use fixed module sizes
snapped to the 300 dpi pixel grid. Manual artwork offsets (``offset_mm`` on a block) are applied
*after* solving - they simulate human artwork edits and are not checked here (the verifier does).
``hide`` on a block ({mode: white_box | white_text | invisible, match: text}) simulates another artwork
error for the seeded-defect evaluation: the text stays in the PDF text layer but is not printed.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import config as C
from .blocks import BLOCKS
from .typeset import INF, Ctx, Item, LayoutError

__all__ = ["LayoutError", "LayoutResult", "Item", "solve", "load_template"]


def load_template(pack: str, market: str) -> tuple[str, dict]:
    """Merge the pack-level template with the market overrides -> (template id, template)."""
    raw = C.load_yaml(C.TEMPLATES / "label_templates.yaml")[pack]
    mk = raw["markets"][market]
    tpl = {k: v for k, v in raw.items() if k != "markets"}
    tpl["styles"] = {**raw["styles"], **mk.get("styles", {})}
    blocks = {k: dict(v) for k, v in raw.get("blocks", {}).items()}
    for slot, ov in mk.get("blocks", {}).items():
        blocks[slot] = {**blocks.get(slot, {}), **ov}
    tpl["blocks"] = blocks
    tpl["bands"] = mk["bands"]
    return f"{pack}_{market}", tpl


@dataclass
class LayoutResult:
    template_id: str
    size_pt: tuple[float, float]
    scale: float
    items: list[Item]
    bands: list[dict]
    min_font_pt: float


def _col_widths(band, blocks, ctx, avail_w, col_gap):
    cols = band["cols"]
    widths: list[float | None] = []
    for col in cols:
        spec = col.get("w", "fill")
        if isinstance(spec, (int, float)):
            widths.append(spec * avail_w)
        elif isinstance(spec, str) and spec.endswith("mm"):
            widths.append(float(spec[:-2]) * C.MM)
        elif spec == "auto":
            nat = max((blocks[s].natural_w(ctx) for s in col["blocks"] if s in blocks), default=0.0)
            widths.append(min(nat, col.get("max", 1.0) * avail_w))
        else:
            widths.append(None)
    present = [i for i, col in enumerate(cols) if any(s in blocks for s in col["blocks"])]
    fixed = sum(widths[i] for i in present if widths[i] is not None)
    n_fill = sum(1 for i in present if widths[i] is None)
    rest = avail_w - fixed - col_gap * (len(present) - 1)
    out = []
    for i, w in enumerate(widths):
        if i not in present:
            out.append(0.0)
        else:
            out.append(w if w is not None else rest / max(n_fill, 1))
    return out, present


def _band_measure(band, blocks, ctx, avail_w, tpl):
    """(content height, column geometry) of a band at scale ctx.s; INF if it cannot fit."""
    col_gap = band.get("col_gap_mm", tpl.get("col_gap_mm", 3.0)) * C.MM
    bgap = band.get("block_gap_mm", tpl.get("block_gap_mm", 1.2)) * C.MM
    widths, present = _col_widths(band, blocks, ctx, avail_w, col_gap)
    heights = []
    for i, col in enumerate(band["cols"]):
        if i not in present:
            heights.append(0.0)
            continue
        if widths[i] <= 0:
            return INF, widths, present, heights
        hs = [blocks[s].height(ctx, widths[i]) for s in col["blocks"] if s in blocks]
        heights.append(sum(hs) + bgap * (len(hs) - 1))
    return (max(heights) if heights else 0.0), widths, present, heights


def _normalise(tpl: dict) -> list[dict]:
    bands = []
    for b in tpl["bands"]:
        b = dict(b)
        if "cols" not in b:
            b["cols"] = [{"w": "fill", "blocks": b.pop("blocks"), "align": b.get("align", "left")}]
        bands.append(b)
    return bands


def solve(spec_blocks: dict[str, dict], tpl: dict, template_id: str) -> LayoutResult:
    W, H = tpl["size_mm"][0] * C.MM, tpl["size_mm"][1] * C.MM
    m = tpl["margin_mm"] * C.MM
    avail_w, avail_h = W - 2 * m, H - 2 * m
    bands = _normalise(tpl)
    blocks = {slot: BLOCKS[b["kind"]](slot, b, tpl) for slot, b in spec_blocks.items()}
    band_gap = tpl.get("band_gap_mm", 1.5) * C.MM

    def evaluate(s: float):
        ctx = Ctx(tpl, s)
        meas, total = [], 0.0
        live = [b for b in bands if any(sl in blocks for c in b["cols"] for sl in c["blocks"])]
        for b in live:
            h, widths, present, col_h = _band_measure(b, blocks, ctx, avail_w, tpl)
            if "height_mm" in b:
                if h > b["height_mm"] * C.MM + 1e-6:
                    return None, f"band '{b['id']}' content {h / C.MM:.1f} mm > fixed {b['height_mm']} mm"
                h = b["height_mm"] * C.MM
            if h == INF:
                bad = [c["blocks"] for i, c in enumerate(b["cols"]) if i in present and col_h[i] == INF] if col_h else []
                return None, f"band '{b['id']}' columns {bad} cannot fit at their minimum sizes"
            meas.append((b, h, widths, present))
            total += h
        total += band_gap * (len(meas) - 1)
        if total > avail_h + 1e-6:
            return None, f"total height {total / C.MM:.1f} mm exceeds {avail_h / C.MM:.1f} mm"
        return (ctx, meas, total), None

    res, why = evaluate(0.0)
    if res is None:
        raise LayoutError(f"{template_id}: {why}")
    lo, hi = 0.0, 1.0
    if evaluate(1.0)[0] is not None:
        lo = 1.0
    else:
        for _ in range(18):
            mid = (lo + hi) / 2
            if evaluate(mid)[0] is not None:
                lo = mid
            else:
                hi = mid
    (ctx, meas, total), _ = evaluate(lo)
    extra = avail_h - total
    fills = [i for i, (b, *_r) in enumerate(meas) if b.get("height") == "fill"]
    items: list[Item] = []
    y = m
    gap_extra = 0.0 if fills else extra / max(len(meas) - 1, 1) * min(1.0, tpl.get("justify", 1.0))
    band_info = []
    for idx, (b, h, widths, present) in enumerate(meas):
        bh = h + (extra / len(fills) if idx in fills else 0.0)
        x = m
        col_gap = b.get("col_gap_mm", tpl.get("col_gap_mm", 3.0)) * C.MM
        bgap = b.get("block_gap_mm", tpl.get("block_gap_mm", 1.2)) * C.MM
        for i, col in enumerate(b["cols"]):
            if i not in present:
                continue
            cw = widths[i]
            slots = [s for s in col["blocks"] if s in blocks]
            hs = [blocks[s].height(ctx, cw) for s in slots]
            content = sum(hs) + bgap * (len(hs) - 1)
            valign = col.get("valign", b.get("valign", "top"))
            cy = y + ((bh - content) / 2 if valign == "center" else (bh - content) if valign == "bottom" else 0.0)
            spread = (bh - content) / max(len(slots) - 1, 1) if valign == "spread" and len(slots) > 1 else 0.0
            for s, hh in zip(slots, hs):
                its = blocks[s].place(ctx, x, cy, cw, col.get("align", "left"))
                off = spec_blocks[s].get("offset_mm")
                if off:  # simulated manual artwork nudge (not checked by the layout engine)
                    dx, dy = off[0] * C.MM, off[1] * C.MM
                    for it in its:
                        it.rect = (it.rect[0] + dx, it.rect[1] + dy, it.rect[2] + dx, it.rect[3] + dy)
                        if "x" in it.data:
                            it.data["x"] += dx
                            it.data["baseline"] += dy
                hide = spec_blocks[s].get("hide")
                if hide:  # simulated artwork error: text kept in the PDF text layer but not printed
                    for it in its:
                        if it.kind == "text" and hide.get("match", "") in it.data["text"]:
                            it.data["hide"] = hide["mode"]
                items += its
                cy += hh + bgap + spread
            x += cw + col_gap
        band_info.append({"id": b["id"], "y_mm": round(y / C.MM, 2), "height_mm": round(bh / C.MM, 2)})
        y += bh
        if idx < len(meas) - 1:
            gap = band_gap + gap_extra
            if b.get("rule_below"):
                items.append(Item("rule", (m, y + gap / 2, W - m, y + gap / 2), b["id"], {"width": 0.5}))
            y += gap
    sizes = [it.data["size"] for it in items if it.kind == "text"]
    return LayoutResult(template_id, (W, H), round(lo, 4), items, band_info, min(sizes) if sizes else 0.0)

