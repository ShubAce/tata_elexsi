"""Automatic redline of two label artifacts (e.g. v1 released vs v2 proposed).

Three independent diffs, all computed from the artifacts themselves:
* pixels  - OpenCV absolute difference of the two 300 dpi proofs, closed and grouped into regions;
* text    - line diff of the two PDF text layers (difflib), with positions;
* barcode - decoded GS1 element strings compared AI by AI;
plus a symbol diff (glyph recognised in each proof). Every pixel region gets a number and the
semantic changes that fall inside it. Output: an annotated side-by-side PNG with numbered callouts,
a row of magnified before/after insets of the changed regions (a symbol change is a few millimetres -
too small to see in a full-label view or a video frame) and a change table, and a JSON change list.
"""
from __future__ import annotations

import difflib
import re
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import artifact as A
from . import config as C
from . import udi, vision

NAVY, BLUE, ORANGE, GREEN = (15, 44, 76), (0, 164, 224), (242, 107, 33), (30, 158, 90)
BG, GRID, MUTED = (244, 246, 249), (214, 221, 230), (92, 106, 122)
FONT_DIR = C.FONT_DIR


def _font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    for name in (("segoeuib.ttf", "calibrib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "calibri.ttf", "arial.ttf")):
        p = FONT_DIR / name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


# ----------------------------------------------------------------------------- diffs
def _pad(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    h, w = max(a.shape[0], b.shape[0]), max(a.shape[1], b.shape[1])
    pa = np.full((h, w), 255, np.uint8)
    pb = np.full((h, w), 255, np.uint8)
    pa[:a.shape[0], :a.shape[1]] = a
    pb[:b.shape[0], :b.shape[1]] = b
    return pa, pb


def pixel_regions(a: np.ndarray, b: np.ndarray, k: float, merge_mm: float = 1.2) -> tuple[list[tuple], float]:
    """Changed regions (px boxes) and the share of changed pixels."""
    pa, pb = _pad(a, b)
    diff = (cv2.absdiff(pa, pb) > 60).astype(np.uint8)
    pct = float(diff.mean() * 100)
    if not diff.any():
        return [], pct
    r = max(2, int(merge_mm * C.MM * k / 2))
    grown = cv2.dilate(diff, cv2.getStructuringElement(cv2.MORPH_RECT, (2 * r + 1, 2 * r + 1)))
    n, _, stats, _ = cv2.connectedComponentsWithStats(grown, connectivity=8)
    boxes = []
    for x, y, w, h, area in stats[1:]:
        sub = diff[y:y + h, x:x + w]
        if sub.sum() < 12:
            continue
        ys, xs = np.where(sub > 0)
        boxes.append((x + int(xs.min()), y + int(ys.min()), x + int(xs.max()) + 1, y + int(ys.max()) + 1))
    boxes.sort(key=lambda bb: (round(bb[1] / (6 * C.MM * k)), bb[0]))
    return boxes, pct


def _tight(ln) -> tuple:
    """Glyph box of a text line from its baselines and font sizes (not the font's full ascent/descent, which
    overlaps the neighbouring lines in tightly set blocks)."""
    if not ln.spans:
        return ln.bbox
    return (ln.bbox[0], min(sp.origin[1] - 0.80 * sp.size for sp in ln.spans), ln.bbox[2],
            max(sp.origin[1] + 0.22 * sp.size for sp in ln.spans))


def text_diff(a: A.Artifact, b: A.Artifact) -> list[dict]:
    """Line-level diff of the PDF text layers (reading order), grouped into replace/insert/delete."""
    la, lb = a.lines, b.lines
    sm = difflib.SequenceMatcher(None, [ln.text for ln in la], [ln.text for ln in lb], autojunk=False)
    out = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        out.append({"op": op, "before": " / ".join(ln.text for ln in la[i1:i2]),
                    "after": " / ".join(ln.text for ln in lb[j1:j2]),
                    "bbox_a": [_tight(ln) for ln in la[i1:i2]], "bbox_b": [_tight(ln) for ln in lb[j1:j2]]})
    return out


def barcode_diff(a: A.Artifact, b: A.Artifact) -> tuple[list[dict], list, list]:
    ba, bb = vision.decode_barcodes(a), vision.decode_barcodes(b)
    out = []
    for x, y in zip(ba, bb):
        ea, eb = dict(x.decoded.elements), dict(y.decoded.elements)
        for ai in list(dict.fromkeys(list(ea) + list(eb))):
            if ea.get(ai) != eb.get(ai):
                out.append({"ai": ai, "title": udi.AI_TABLE.get(ai, {}).get("title", ai), "before": ea.get(ai),
                            "after": eb.get(ai), "bbox_px": list(y.bbox_px)})
    if len(ba) != len(bb):
        out.append({"ai": "-", "title": "barcode count", "before": len(ba), "after": len(bb), "bbox_px": None})
    return out, ba, bb


def symbol_diff(a: A.Artifact, b: A.Artifact, ba, bb) -> list[dict]:
    ha, hb = vision.detect_symbols(a, ba), vision.detect_symbols(b, bb)

    def iou(p, q):
        ix = max(0, min(p[2], q[2]) - max(p[0], q[0]))
        iy = max(0, min(p[3], q[3]) - max(p[1], q[1]))
        inter = ix * iy
        return inter / float((p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - inter or 1)

    out, used = [], set()
    for h in hb:
        m = max(((iou(h.bbox_px, g.bbox_px), i) for i, g in enumerate(ha)), default=(0, None))
        if m[0] > 0.3:
            used.add(m[1])
            if ha[m[1]].glyph != h.glyph:
                out.append({"before": ha[m[1]].glyph, "after": h.glyph, "bbox_px": list(h.bbox_px)})
        else:
            out.append({"before": None, "after": h.glyph, "bbox_px": list(h.bbox_px)})
    out += [{"before": g.glyph, "after": None, "bbox_px": list(g.bbox_px)} for i, g in enumerate(ha) if i not in used]
    return out


def _hit(box_px, bb_pt, k) -> bool:
    if not bb_pt:
        return False
    x0, y0, x1, y1 = (v * k for v in bb_pt)
    return x0 < box_px[2] + 4 and box_px[0] - 4 < x1 and y0 < box_px[3] + 4 and box_px[1] - 4 < y1


def _glyph_name(g: str | None) -> str:
    return "-" if g is None else g.upper().replace("_", " ") if g in ("ec_rep", "eu_rep", "udi", "md", "ref", "lot") \
        else g.replace("_", " ")


def _px(bb_pt, k) -> list[int]:
    return [int(bb_pt[0] * k), int(bb_pt[1] * k), int(np.ceil(bb_pt[2] * k)), int(np.ceil(bb_pt[3] * k))]


def _union(boxes) -> list[int]:
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def _overlap(p, q, tol: int = 4) -> bool:
    return p[0] < q[2] + tol and q[0] < p[2] + tol and p[1] < q[3] + tol and q[1] < p[3] + tol


def assemble(regions, tdiff, bdiff, sdiff, a: A.Artifact, b: A.Artifact) -> list[dict]:
    """Attach semantic changes to pixel regions; each change is highlighted over the whole element
    (symbol, text line, barcode) it belongs to. Regions that share an element are merged."""
    k = b.k
    groups: list[dict] = []
    for box in regions:
        items, boxes = [], [list(box)]
        for sd in sdiff:
            if _overlap(box, sd["bbox_px"]):
                items.append(("symbol", _glyph_name(sd["before"]), _glyph_name(sd["after"])))
                boxes.append(sd["bbox_px"])
        for t in tdiff:
            hit_b = [bb for bb in t["bbox_b"] if _hit(box, bb, k)]
            hit_a = [bb for bb in t["bbox_a"] if _hit(box, bb, a.k)]
            if hit_b or hit_a:
                kind = "revision" if "LBL-" in (t["before"] + t["after"]) else "text"
                items.append((kind, t["before"] or "-", t["after"] or "-"))
                boxes += [_px(bb, k) for bb in t["bbox_b"]] or [_px(bb, a.k) for bb in t["bbox_a"]]
        for c in bdiff:
            if c["bbox_px"] and _overlap(box, c["bbox_px"]):
                items.append(("barcode", f"({c['ai']}) {c['before']}", f"({c['ai']}) {c['after']}"))
                boxes.append(c["bbox_px"])
        ub = _union(boxes)
        merged = next((g for g in groups if _overlap(g["box"], ub, 0)), None)
        if merged:
            merged["box"] = _union([merged["box"], ub])
            merged["items"] += items
        else:
            groups.append({"box": ub, "items": items})
    groups.sort(key=lambda g: (round(g["box"][1] / (6 * C.MM * k)), g["box"][0]))
    changes = []
    for n, g in enumerate(groups, 1):
        items = list(dict.fromkeys(g["items"]))
        kinds = sorted({i[0] for i in items}) or ["graphic"]
        changes.append({"n": n, "bbox_px": [int(v) for v in g["box"]], "kinds": kinds,
                        "items": [{"kind": i[0], "before": i[1], "after": i[2]} for i in items]})
    return changes


def compare(a_pdf, a_png, b_pdf, b_png, out_png: str | Path | None = None, out_json: str | Path | None = None,
            title: str = "", subtitle: str = "", labels: tuple[str, str] = ("before", "after")) -> dict:
    """Redline two artifacts; optionally write the annotated PNG and the JSON change list."""
    a, b = A.load(a_pdf, a_png), A.load(b_pdf, b_png)
    regions, pct = pixel_regions(a.gray, b.gray, b.k)
    tdiff = text_diff(a, b)
    bdiff, ba, bb = barcode_diff(a, b)
    sdiff = symbol_diff(a, b, ba, bb)
    changes = assemble(regions, tdiff, bdiff, sdiff, a, b)
    res = {"title": title, "subtitle": subtitle, "labels": list(labels), "changed_pixels_pct": round(pct, 3),
           "regions": len(regions), "changes": changes,
           "text_changes": [{k: v for k, v in t.items() if not k.startswith("bbox")} for t in tdiff],
           "barcode_changes": [{k: v for k, v in c.items() if k != "bbox_px"} for c in bdiff],
           "symbol_changes": [{k: v for k, v in s.items() if k != "bbox_px"} for s in sdiff],
           "a": {"pdf": str(a_pdf), "pdf_sha256": a.pdf_sha256}, "b": {"pdf": str(b_pdf), "pdf_sha256": b.pdf_sha256}}
    if out_png:
        render(a, b, res, out_png)
        res["png"] = str(out_png)
    if out_json:
        C.write_json(out_json, res)
    return res


# ----------------------------------------------------------------------------- rendering
def _has_cjk(text: str) -> bool:
    return any(0x3000 <= ord(c) <= 0x9FFF or 0xFF00 <= ord(c) <= 0xFFEF for c in str(text))


def _cjk_font(size: int):
    try:
        return ImageFont.truetype(str(C.FONTS["ja"]), size)
    except OSError:
        return None


def _wrap(d: ImageDraw.ImageDraw, text: str, font, width: int, max_lines: int = 2) -> list[str]:
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
            while d.textlength(cur, font=font) > width and len(cur) > 4:
                cut = len(cur) - 1
                while cut > 1 and d.textlength(cur[:cut], font=font) > width:
                    cut -= 1
                lines.append(cur[:cut])
                cur = cur[cut:]
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while d.textlength(lines[-1] + " ...", font=font) > width and len(lines[-1]) > 3:
            lines[-1] = lines[-1][:-1]
        lines[-1] += " ..."
    return lines


def _badge_xy(ink: np.ndarray, box, r: int, taken, others=()) -> tuple[int, int]:
    """Callout position next to ``box`` (panel pixels) that covers the least label ink."""
    x0, y0, x1, y1 = box
    H, W = ink.shape
    cands = [(x0 - r + 2, y0 - r + 2), (x0 + r, y0 - r - 3), (x1 - r, y0 - r - 3), (x0 - r - 3, (y0 + y1) // 2),
             (x1 + r + 3, (y0 + y1) // 2), (x0 + r, y1 + r + 3), (x1 + r - 2, y0 - r + 2)]
    best, best_cost = None, None
    for i, (cx, cy) in enumerate(cands):
        cx, cy = int(min(max(cx, r), W - r)), int(min(max(cy, r), H - r))
        cost = float(ink[cy - r:cy + r, cx - r:cx + r].mean()) + 0.002 * i
        if any(cx - r < t[2] and t[0] < cx + r and cy - r < t[3] and t[1] < cy + r for t in taken):
            cost += 1.0
        if any(cx - r < t[2] and t[0] < cx + r and cy - r < t[3] and t[1] < cy + r for t in others):
            cost += 0.5
        if best_cost is None or cost < best_cost:
            best, best_cost = (cx, cy), cost
    return best


def _free(ink: np.ndarray, box, side: str, limit: int) -> int:
    """Ink-free pixels next to ``box`` on one side (up to ``limit``)."""
    x0, y0, x1, y1 = box
    H, W = ink.shape
    xa, xb, ya, yb = max(0, x0), min(W, x1), max(0, y0), min(H, y1)
    n = 0
    while n < limit:
        if side == "top":
            r = y0 - 1 - n
            if r < 0 or ink[r, xa:xb].any():
                break
        elif side == "bottom":
            r = y1 + n
            if r >= H or ink[r, xa:xb].any():
                break
        elif side == "left":
            c = x0 - 1 - n
            if c < 0 or ink[ya:yb, c].any():
                break
        else:
            c = x1 + n
            if c >= W or ink[ya:yb, c].any():
                break
        n += 1
    return n


def _margins(ink: np.ndarray, box, mmax: int = 6) -> tuple[int, int, int, int]:
    """Margins (left, top, right, bottom) around a highlight that stay inside the free space, so a highlight
    never runs through the neighbouring (unchanged) lines."""
    lim = 2 * mmax + 2
    return tuple(max(0, min(mmax, _free(ink, box, side, lim) // 2)) for side in ("left", "top", "right", "bottom"))


def _describe(ch: dict) -> tuple[str, str, str]:
    kinds = ch["kinds"]
    label = {"symbol": "Symbol", "text": "Text", "barcode": "UDI barcode", "graphic": "Graphic",
             "revision": "Revision"}
    what = " + ".join(label[k] for k in kinds)
    if kinds == ["text"]:
        txt = " ".join(str(i["before"]) + " " + str(i["after"]) for i in ch["items"])
        if re.fullmatch(r"[\s\-/]*\(\d{2}\)\S+.*", txt.strip()):
            what = "UDI HRI"
        elif re.search(r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}", txt) and len(txt) < 40:
            what = "Date"
        elif re.search(r"(?i)warning|exceed|nicht|ne pas|non superare|no superar|しないこと", txt):
            what = "Warning text"
    before = "; ".join(dict.fromkeys(i["before"] for i in ch["items"])) or "(layout / graphic change)"
    after = "; ".join(dict.fromkeys(i["after"] for i in ch["items"])) or "(layout / graphic change)"
    return what, before, after


INSET_MAX = 3                     # magnified before/after insets per redline
INSET_ZOOM = 3.2                  # magnification relative to the side-by-side panels


def _inset_changes(changes: list[dict]) -> list[dict]:
    """Changes worth magnifying: symbols and barcodes first, then text; the revision line last."""
    order = {"symbol": 0, "barcode": 1, "text": 2, "graphic": 3, "revision": 4}
    main = [c for c in changes if set(c["kinds"]) - {"revision"}]          # the revision line is in the table
    return sorted(main or changes, key=lambda c: min(order.get(k, 5) for k in c["kinds"]))[:INSET_MAX]


def _crop(g: np.ndarray, box, mx: int, my: int) -> np.ndarray:
    x0, y0, x1, y1 = box
    H, W = g.shape
    return g[max(0, y0 - my):min(H, y1 + my), max(0, x0 - mx):min(W, x1 + mx)]


def _insets(ga, gb, changes, s: float, width: int, pad: int) -> tuple[list, int]:
    """[(change, before tile, after tile)] scaled to INSET_ZOOM x the panel scale, and the row height."""
    picks = _inset_changes(changes)
    if not picks:
        return [], 0
    slot_w = (width - 2 * pad - 40 * (INSET_MAX - 1)) // INSET_MAX
    out, row_h = [], 0
    for ch in picks:
        x0, y0, x1, y1 = ch["bbox_px"]
        if set(ch["kinds"]) <= {"text", "revision"}:          # a text line: no neighbouring lines in the crop
            mx, my = max(10, int(0.05 * (x1 - x0))), max(4, int(0.12 * (y1 - y0)))
        else:
            mx, my = max(14, int(0.15 * (x1 - x0))), max(14, int(0.35 * (y1 - y0)))
        ca, cb = _crop(ga, (x0, y0, x1, y1), mx, my), _crop(gb, (x0, y0, x1, y1), mx, my)
        h, w = max(ca.shape[0], cb.shape[0]), max(ca.shape[1], cb.shape[1])
        z = min(INSET_ZOOM * s, (slot_w - 60) / 2 / max(w, 1), 300 / max(h, 1))
        if z < 1.5 * s:            # a long text line cannot be magnified usefully - it is in the change table
            continue
        size = (max(1, int(w * z)), max(1, int(h * z)))
        ta = Image.fromarray(ca).convert("RGB").resize(size, Image.LANCZOS)
        tb = Image.fromarray(cb).convert("RGB").resize(size, Image.LANCZOS)
        out.append((ch, ta, tb, round(z / s, 1)))
        row_h = max(row_h, size[1])
    return out, (row_h + 78) if out else 0


def render(a: A.Artifact, b: A.Artifact, res: dict, out_png: str | Path, target_w: int = 2200) -> None:
    """Side-by-side redline with numbered callouts and a change table (presentation quality)."""
    ga, gb = _pad(a.gray, b.gray)
    H, W = ga.shape
    pad, gap, head = 40, 48, 150
    s = min(1.0, (target_w - 2 * pad - gap) / (2 * W))
    pw, ph = int(W * s), int(H * s)
    ft, fs, fl, fb, fn = _font(True, 38), _font(False, 25), _font(True, 26), _font(False, 24), _font(True, 23)
    fbj = _cjk_font(24) or fb
    changes = res["changes"]
    col = [70, 240, 0, 0]
    width = 2 * pw + gap + 2 * pad
    tw = width - 2 * pad
    col[2] = int((tw - col[0] - col[1]) / 2)
    col[3] = tw - col[0] - col[1] - col[2]
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    rows = []
    for ch in changes:
        what, before, after = _describe(ch)
        lb = _wrap(probe, before, fbj if _has_cjk(before) else fb, col[2] - 24, 3)
        la = _wrap(probe, after, fbj if _has_cjk(after) else fb, col[3] - 24, 3)
        rows.append((ch["n"], what, lb, la, max(len(lb), len(la), 1) * 31 + 22))
    table_h = 56 + sum(r[4] for r in rows) + (0 if rows else 60)
    insets, inset_h = _insets(ga, gb, changes, s, width, pad)
    total_h = head + 52 + ph + 40 + inset_h + table_h + 70
    img = Image.new("RGB", (width, total_h), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, width, head - 22], fill=NAVY)
    d.rectangle([0, head - 22, width, head - 16], fill=ORANGE)
    d.text((pad, 20), res.get("title") or "Redline", fill="white", font=ft)
    # same precision as the stored value and the Studio (3 decimals: 0.014 %)
    stats = (f"{len(changes)} {'change' if len(changes) == 1 else 'changes'}  ·  "
             f"{res['changed_pixels_pct']:.3f} % of pixels  ·  "
             f"text {len(res['text_changes'])}  ·  barcode {len(res['barcode_changes'])}  ·  "
             f"symbol {len(res['symbol_changes'])}")
    d.text((width - pad, 30), stats, fill=(196, 212, 230), font=fs, anchor="ra")
    d.text((pad, 78), res.get("subtitle") or "", fill=(196, 212, 230), font=fs)
    y0 = head + 40
    for i, (g, lab) in enumerate(((ga, res["labels"][0]), (gb, res["labels"][1]))):
        x0 = pad + i * (pw + gap)
        d.text((x0, y0 - 34), lab, fill=NAVY if i else MUTED, font=fl)
        tile = Image.fromarray(g).convert("RGB").resize((pw, ph), Image.LANCZOS)
        d.rectangle([x0 - 3, y0 - 3, x0 + pw + 2, y0 + ph + 2], outline=GRID, width=3)
        layer = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ink = np.asarray(tile.convert("L")) < 160
        geo = []
        for ch in changes:
            bx = tuple(int(v * s) for v in ch["bbox_px"])
            text_like = set(ch["kinds"]) <= {"text", "revision"}
            ml, mt, mr, mb = _margins(ink, bx, 3 if text_like else 6)
            hb = (bx[0] - ml, bx[1] - mt, bx[2] + mr, bx[3] + mb)
            geo.append((ch, bx, hb, text_like))
            ld.rounded_rectangle(list(hb), radius=3 if text_like else 6, fill=ORANGE + (64 if text_like else 46,))
        img.paste(Image.alpha_composite(tile.convert("RGBA"), layer).convert("RGB"), (x0, y0))
        boxes = [g[2] for g in geo]
        taken: list[tuple[int, int, int, int]] = []
        for ch, bx, hb, text_like in geo:
            if text_like:      # change bar in the gutter left of the line - never an outline across other lines
                d.rectangle([x0 + hb[0] - 7, y0 + hb[1], x0 + hb[0] - 3, y0 + hb[3]], fill=ORANGE)
            else:
                d.rounded_rectangle([x0 + hb[0], y0 + hb[1], x0 + hb[2], y0 + hb[3]], radius=6, outline=ORANGE, width=3)
            r = 17
            others = [b for b in boxes if b != hb]
            cx, cy = _badge_xy(ink, (hb[0] - (8 if text_like else 0), hb[1], hb[2], hb[3]), r, taken, others)
            taken.append((cx - r, cy - r, cx + r, cy + r))
            cx, cy = cx + x0, cy + y0
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=ORANGE, outline="white", width=3)
            d.text((cx, cy + 1), str(ch["n"]), fill="white", font=fn, anchor="mm")
    y = y0 + ph + 40
    if insets:                 # magnified before -> after of the changed regions
        slot_w = (width - 2 * pad - 40 * (INSET_MAX - 1)) // INSET_MAX
        d.text((pad, y - 8), "Magnified — changed regions, before → after", fill=NAVY, font=fl)
        for i, (ch, ta, tb, zoom) in enumerate(insets):
            x = pad + 12 + i * (slot_w + 40)
            ty = y + 36
            d.rectangle([x - 2, ty - 2, x + ta.width + 1, ty + ta.height + 1], outline=GRID, width=2)
            img.paste(ta, (x, ty))
            ax_ = x + ta.width + 30
            d.text((ax_ - 15, ty + ta.height // 2), "→", fill=ORANGE, font=_font(True, 34), anchor="mm")
            d.rectangle([ax_ - 2, ty - 2, ax_ + tb.width + 1, ty + tb.height + 1], outline=ORANGE, width=3)
            img.paste(tb, (ax_, ty))
            r = 16
            d.ellipse([x - r + 2, ty - r + 2, x + r + 2, ty + r + 2], fill=ORANGE, outline="white", width=3)
            d.text((x + 2, ty + 3), str(ch["n"]), fill="white", font=fn, anchor="mm")
            d.text((x, ty + ta.height + 8), f"before → after · {zoom:g}x the panels", fill=MUTED, font=_font(False, 20))
        y += inset_h
    d.rectangle([pad, y, width - pad, y + 48], fill=NAVY)
    hx = pad
    for w, t in zip(col, ("#", "Change", res["labels"][0], res["labels"][1])):
        d.text((hx + 14, y + 11), t, fill="white", font=fl)
        hx += w
    y += 48
    if not rows:
        d.text((pad + 14, y + 16), "No differences found (pixel, text, barcode and symbol diffs are empty).",
               fill=MUTED, font=fb)
    for i, (n, what, lb, la, rh) in enumerate(rows):
        d.rectangle([pad, y, width - pad, y + rh], fill="white" if i % 2 == 0 else (249, 250, 252))
        r = 16
        d.ellipse([pad + 35 - r, y + 26 - r, pad + 35 + r, y + 26 + r], fill=ORANGE)
        d.text((pad + 35, y + 27), str(n), fill="white", font=fn, anchor="mm")
        d.text((pad + col[0] + 14, y + 12), what, fill=NAVY, font=fl)
        for j, ln in enumerate(lb):
            d.text((pad + col[0] + col[1] + 14, y + 12 + 31 * j), ln, fill=(150, 42, 42),
                   font=fbj if _has_cjk(ln) else fb)
        for j, ln in enumerate(la):
            d.text((pad + col[0] + col[1] + col[2] + 14, y + 12 + 31 * j), ln, fill=(18, 110, 60),
                   font=fbj if _has_cjk(ln) else fb)
        y += rh
        d.line([pad, y, width - pad, y], fill=GRID, width=1)
    d.text((pad, total_h - 46), "LabelTwin redline — pixel diff (OpenCV) + text diff (PDF text layer) + GS1 barcode "
                                "data diff + symbol recognition. Synthetic demo data.", fill=MUTED, font=_font(False, 21))
    img.save(out_png, optimize=True)
