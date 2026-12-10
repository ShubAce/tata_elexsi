"""Layout blocks: measure (natural width, height at a width) and place content as items.

Every block kind maps to one LabelSpec block kind (text, multilang, symbol_value, symbol_text,
symbol_row, datamatrix, gs1_128, ce_mark). Heights are ``INF`` when content cannot fit, which
makes the solver shrink the typographic scale or report a layout error.
"""
from __future__ import annotations

from . import config as C
from . import symbols, udi
from .typeset import INF, Ctx, Item, _ax, font


class Block:
    def __init__(self, slot: str, b: dict, tpl: dict):
        self.slot, self.b, self.tpl = slot, b, tpl
        self.cfg = tpl.get("blocks", {}).get(slot, {})
        self._memo: dict = {}

    def encoded(self, symbology: str):
        """Module matrix / bar pattern of the block's GS1 data (encoded once with libzint)."""
        if symbology not in self._memo:
            self._memo[symbology] = udi.encode_modules(
                symbology, [tuple(e) for e in self.b["gs1"]], self.b.get("nocheck", False))
        return self._memo[symbology]

    def p(self, key, default=None):
        return self.b.get(key, self.cfg.get(key, default))

    def natural_w(self, ctx: Ctx) -> float:
        raise NotImplementedError

    def height(self, ctx: Ctx, w: float) -> float:
        raise NotImplementedError

    def place(self, ctx: Ctx, x: float, y: float, w: float, align: str) -> list[Item]:
        raise NotImplementedError


class TextBlock(Block):
    def _lines(self):
        return [(ln["text"], ln.get("style", self.p("style", "body"))) if isinstance(ln, dict)
                else (ln, self.p("style", "body")) for ln in self.b["lines"]]

    def natural_w(self, ctx):
        return max((ctx.tw(t, st) for t, st in self._lines()), default=0.0)

    def _wrapped(self, ctx, w):
        out = []
        for t, st in self._lines():
            ws = ctx.wrap(t, st, w)
            if ws is None:
                return None
            out += [(x, st) for x in ws]
        return out

    def height(self, ctx, w):
        ws = self._wrapped(ctx, w)
        return INF if ws is None else sum(ctx.lh(st) for _, st in ws)

    def place(self, ctx, x, y, w, align):
        items = []
        for t, st in self._wrapped(ctx, w):
            lh = ctx.lh(st)
            items.append(ctx.text_item(self.slot, t, st, _ax(self.p("align", align), x, w, ctx.tw(t, st)), y, lh))
            y += lh
        return items


class MultilangBlock(Block):
    def _tagw(self, ctx):
        return max(ctx.tw(r["tag"], self.p("tag_style", "tag")) for r in self.b["rows"]) + 1.3 * C.MM

    def natural_w(self, ctx):
        st = self.p("style", "lang")
        return self._tagw(ctx) + max(ctx.tw(t, st) for r in self.b["rows"] for t in r["lines"])

    def _rows(self, ctx, w):
        st, tw = self.p("style", "lang"), self._tagw(ctx)
        rows = []
        for r in self.b["rows"]:
            lines = []
            for t in r["lines"]:
                ws = ctx.wrap(t, st, w - tw)
                if ws is None:
                    return None
                lines += ws
            rows.append((r["tag"], lines))
        return rows

    def height(self, ctx, w):
        rows = self._rows(ctx, w)
        if rows is None:
            return INF
        gap = self.p("row_gap_mm", 0.0) * C.MM
        return sum(len(l) for _, l in rows) * ctx.lh(self.p("style", "lang")) + gap * (len(rows) - 1)

    def place(self, ctx, x, y, w, align):
        st, tst, tw = self.p("style", "lang"), self.p("tag_style", "tag"), self._tagw(ctx)
        lh, gap, items = ctx.lh(st), self.p("row_gap_mm", 0.0) * C.MM, []
        for tag, lines in self._rows(ctx, w):
            items.append(ctx.text_item(self.slot, tag, tst, x, y, lh))
            for ln in lines:
                items.append(ctx.text_item(self.slot, ln, st, x + tw, y, lh))
                y += lh
            y += gap
        return items


class SymbolValueBlock(Block):
    """Symbol followed by its data (REF, LOT, dates). ``slot_aspect`` reserves a common glyph
    width so that values in one column line up."""

    def _dims(self, ctx):
        gh = ctx.mm(self.p("sym", [4, 5]))
        slot = max(symbols.aspect(self.b["glyph"]), self.p("slot_aspect", 0.0)) * gh
        return gh, slot, self.p("gap_mm", 1.4) * C.MM

    def natural_w(self, ctx):
        gh, gw, gap = self._dims(ctx)
        return gw + gap + ctx.tw(self.b["value"], self.p("style", "value"))

    def height(self, ctx, w):
        gh, _, _ = self._dims(ctx)
        return INF if self.natural_w(ctx) > w + 1e-6 else max(gh, ctx.lh(self.p("style", "value")))

    def place(self, ctx, x, y, w, align):
        gh, gw, gap = self._dims(ctx)
        st = self.p("style", "value")
        x = _ax(align, x, w, self.natural_w(ctx))
        h = max(gh, ctx.lh(st))
        gy = y + (h - gh) / 2
        aw = symbols.aspect(self.b["glyph"]) * gh
        gx = x + (gw - aw) / 2
        g = Item("glyph", (gx, gy, gx + aw, gy + gh), self.slot, {"glyph": self.b["glyph"]})
        t = ctx.text_item(self.slot, self.b["value"], st, x + gw + gap, y + (h - ctx.lh(st)) / 2, ctx.lh(st))
        return [g, t]


class SymbolTextBlock(Block):
    def _dims(self, ctx):
        gh = ctx.mm(self.p("sym", [4, 5]))
        return gh, symbols.aspect(self.b["glyph"]) * gh, self.p("gap_mm", 1.5) * C.MM

    def natural_w(self, ctx):
        gh, gw, gap = self._dims(ctx)
        return gw + gap + max(ctx.tw(t, self.p("style", "addr")) for t in self.b["lines"])

    def _wrapped(self, ctx, w):
        gh, gw, gap = self._dims(ctx)
        out = []
        for t in self.b["lines"]:
            ws = ctx.wrap(t, self.p("style", "addr"), w - gw - gap)
            if ws is None:
                return None
            out += ws
        return out

    def height(self, ctx, w):
        ws = self._wrapped(ctx, w)
        gh, _, _ = self._dims(ctx)
        return INF if ws is None else max(gh, len(ws) * ctx.lh(self.p("style", "addr")))

    def place(self, ctx, x, y, w, align):
        gh, gw, gap = self._dims(ctx)
        st = self.p("style", "addr")
        items = [Item("glyph", (x, y, x + gw, y + gh), self.slot, {"glyph": self.b["glyph"]})]
        ty = y
        for ln in self._wrapped(ctx, w):
            items.append(ctx.text_item(self.slot, ln, st, x + gw + gap, ty, ctx.lh(st)))
            ty += ctx.lh(st)
        return items


class SymbolRowBlock(Block):
    def _gh(self, ctx):
        return ctx.mm(self.p("sym", [5, 6]))

    def _widths(self, ctx):
        gh = self._gh(ctx)
        return [symbols.aspect(g) * gh for g in self.b["glyphs"]]

    def natural_w(self, ctx):
        gap = self.p("gap_mm", 2.0) * C.MM
        if self.b.get("captions"):
            n = self.p("per_row", len(self.b["glyphs"]))
            return n * max(self._widths(ctx)) + (n - 1) * gap
        return sum(self._widths(ctx)) + gap * (len(self.b["glyphs"]) - 1)

    def _rows(self, ctx, w):
        gap, ws = self.p("gap_mm", 2.0) * C.MM, self._widths(ctx)
        if self.b.get("captions"):
            n = self.p("per_row", len(ws))
            return [list(range(i, min(i + n, len(ws)))) for i in range(0, len(ws), n)]
        rows, cur, cw = [], [], 0.0
        for i, gw in enumerate(ws):
            if cur and cw + gap + gw > w + 1e-6:
                rows.append(cur)
                cur, cw = [], 0.0
            if gw > w + 1e-6:
                return None
            cw = cw + (gap if cur else 0) + gw
            cur.append(i)
        return rows + ([cur] if cur else [])

    def _cell_layout(self, ctx, w):
        """Caption grid: (cell width, wrapped captions per glyph) or None."""
        n, gap = self.p("per_row", len(self.b["glyphs"])), self.p("gap_mm", 2.0) * C.MM
        cw = (w - gap * (n - 1)) / n
        caps = []
        for cap in self.b["captions"]:
            ws = ctx.wrap(cap, self.p("caption_style", "caption"), cw)
            if ws is None or len(ws) > self.p("max_caption_lines", 3):
                return None
            caps.append(ws)
        return cw, caps

    def height(self, ctx, w):
        rows = self._rows(ctx, w)
        if rows is None or len(rows) > self.p("max_rows", 2):
            return INF
        gh, rgap = self._gh(ctx), self.p("row_gap_mm", 1.2) * C.MM
        if not self.b.get("captions"):
            return len(rows) * gh + (len(rows) - 1) * rgap
        cl = self._cell_layout(ctx, w)
        if cl is None:
            return INF
        lh = ctx.lh(self.p("caption_style", "caption"))
        hs = [gh + 0.8 * C.MM + max(len(cl[1][i]) for i in r) * lh for r in rows]
        return sum(hs) + (len(rows) - 1) * rgap

    def place(self, ctx, x, y, w, align):
        gh, ws, items = self._gh(ctx), self._widths(ctx), []
        gap, rgap = self.p("gap_mm", 2.0) * C.MM, self.p("row_gap_mm", 1.2) * C.MM
        rows = self._rows(ctx, w)
        if self.b.get("captions"):
            cw, caps = self._cell_layout(ctx, w)
            cst = self.p("caption_style", "caption")
            lh = ctx.lh(cst)
            for r in rows:
                for k, i in enumerate(r):
                    cx = x + k * (cw + gap)
                    a = symbols.aspect(self.b["glyphs"][i])
                    g_h = min(gh, (cw - 0.6 * C.MM) / a)
                    gx, gy = cx + (cw - a * g_h) / 2, y + (gh - g_h) / 2
                    items.append(Item("glyph", (gx, gy, gx + a * g_h, gy + g_h), self.slot,
                                      {"glyph": self.b["glyphs"][i]}))
                    ty = y + gh + 0.8 * C.MM
                    for ln in caps[i]:
                        items.append(ctx.text_item(self.slot, ln, cst, cx + (cw - ctx.tw(ln, cst)) / 2, ty, lh))
                        ty += lh
                y += gh + 0.8 * C.MM + max(len(caps[i]) for i in r) * lh + rgap
            return items
        for r in rows:
            used = sum(ws[i] for i in r)
            g = (w - used) / (len(r) - 1) if self.p("distribute", False) and len(r) > 1 else gap
            cx = x if self.p("distribute", False) else _ax(align, x, w, used + gap * (len(r) - 1))
            for i in r:
                items.append(Item("glyph", (cx, y, cx + ws[i], y + gh), self.slot, {"glyph": self.b["glyphs"][i]}))
                cx += ws[i] + g
            y += gh + rgap
        return items


def _snap(v: float) -> float:
    return round(v / C.PX_PT) * C.PX_PT


class DataMatrixBlock(Block):
    def _dims(self, ctx):
        mod = self.encoded("GS1_DATAMATRIX")
        X = self.p("x_px", 5) * C.PX_PT
        q = self.p("quiet_modules", 2)
        side = (mod.shape[1] + 2 * q) * X, (mod.shape[0] + 2 * q) * X
        hst = self.p("hri_style", "hri")
        gl = self.p("udi_glyph")
        gh = ctx.mm(self.p("udi_sym", [3, 3.5])) if gl else 0.0
        hw = max([ctx.tw(t, hst) for t in self.b["hri_lines"]] + [symbols.aspect(gl) * gh if gl else 0])
        hh = gh + (0.8 * C.MM if gl else 0) + len(self.b["hri_lines"]) * ctx.lh(hst)
        return mod, X, q, side, hw, hh, gh

    def natural_w(self, ctx):
        _, _, _, side, hw, _, _ = self._dims(ctx)
        return side[0] + self.p("hri_gap_mm", 0.8) * C.MM + hw

    def height(self, ctx, w):
        _, _, _, side, _, hh, _ = self._dims(ctx)
        return INF if self.natural_w(ctx) > w + 1e-6 else max(side[1], hh)

    def place(self, ctx, x, y, w, align):
        mod, X, q, side, hw, hh, gh = self._dims(ctx)
        x = _ax(align, x, w, self.natural_w(ctx))
        h = max(side[1], hh)
        ox, oy = _snap(x + q * X), _snap(y + (h - side[1]) / 2 + q * X)
        items = [Item("dm", (ox, oy, ox + mod.shape[1] * X, oy + mod.shape[0] * X), self.slot,
                      {"modules": mod.astype(int).tolist(), "module": X, "quiet": q * X})]
        tx, ty = x + side[0] + self.p("hri_gap_mm", 0.8) * C.MM, y + (h - hh) / 2
        gl = self.p("udi_glyph")
        if gl:
            items.append(Item("glyph", (tx, ty, tx + symbols.aspect(gl) * gh, ty + gh), self.slot, {"glyph": gl}))
            ty += gh + 0.8 * C.MM
        hst = self.p("hri_style", "hri")
        for t in self.b["hri_lines"]:
            items.append(ctx.text_item(self.slot, t, hst, tx, ty, ctx.lh(hst)))
            ty += ctx.lh(hst)
        return items


class GS1128Block(Block):
    def _dims(self, ctx):
        bars = self.encoded("GS1_128")
        X, q = self.p("x_px", 4) * C.PX_PT, self.p("quiet_modules", 11)
        bw, bh = (len(bars) + 2 * q) * X, self.p("bar_height_mm", 14) * C.MM
        gl = self.p("udi_glyph")
        gh = ctx.mm(self.p("udi_sym", [4, 5])) if gl else 0.0
        gw = symbols.aspect(gl) * gh + 1.0 * C.MM if gl else 0.0
        hst = self.p("hri_style", "hri")
        return bars, X, q, bw, bh, gl, gh, gw, hst

    def natural_w(self, ctx):
        bars, X, q, bw, bh, gl, gh, gw, hst = self._dims(ctx)
        return gw + max(bw, ctx.tw(self.b["hri"], hst))

    def height(self, ctx, w):
        bars, X, q, bw, bh, gl, gh, gw, hst = self._dims(ctx)
        return INF if self.natural_w(ctx) > w + 1e-6 else max(bh + 0.8 * C.MM + ctx.lh(hst), gh)

    def place(self, ctx, x, y, w, align):
        bars, X, q, bw, bh, gl, gh, gw, hst = self._dims(ctx)
        x = _ax(align, x, w, self.natural_w(ctx))
        items = []
        if gl:
            gy = y + (bh - gh) / 2
            items.append(Item("glyph", (x, gy, x + gw - 1.0 * C.MM, gy + gh), self.slot, {"glyph": gl}))
        ox, oy = _snap(x + gw + q * X), _snap(y)
        items.append(Item("bars", (ox, oy, ox + len(bars) * X, oy + bh), self.slot,
                          {"bars": "".join("1" if b else "0" for b in bars), "module": X, "quiet": q * X}))
        tw = ctx.tw(self.b["hri"], hst)
        items.append(ctx.text_item(self.slot, self.b["hri"], hst, ox + (len(bars) * X - tw) / 2,
                                   oy + bh + 0.8 * C.MM, ctx.lh(hst)))
        return items


class CEBlock(Block):
    def _dims(self, ctx):
        ch = ctx.mm(self.p("sym", [5.0, 6.5]))
        return ch, symbols.aspect("ce") * ch, self.p("nb_style", "nb")

    def natural_w(self, ctx):
        ch, cw, st = self._dims(ctx)
        return cw + 1.2 * C.MM + ctx.tw(self.b["nb"], st)

    def height(self, ctx, w):
        return INF if self.natural_w(ctx) > w + 1e-6 else self._dims(ctx)[0]

    def place(self, ctx, x, y, w, align):
        ch, cw, st = self._dims(ctx)
        x = _ax(align, x, w, self.natural_w(ctx))
        items = [Item("glyph", (x, y, x + cw, y + ch), self.slot, {"glyph": "ce"})]
        f, sz = font(ctx.fkey(st)), ctx.size(st)
        base = y + ch - 0.02 * ch
        tx = x + cw + 1.2 * C.MM
        items.append(Item("text", (tx, base - f.ascender * sz, tx + ctx.tw(self.b["nb"], st), base - f.descender * sz),
                          self.slot, {"text": self.b["nb"], "font": ctx.fkey(st), "size": round(sz, 3),
                                      "x": tx, "baseline": base}))
        return items


BLOCKS = {"text": TextBlock, "multilang": MultilangBlock, "symbol_value": SymbolValueBlock,
          "symbol_text": SymbolTextBlock, "symbol_row": SymbolRowBlock, "datamatrix": DataMatrixBlock,
          "gs1_128": GS1128Block, "ce_mark": CEBlock}


