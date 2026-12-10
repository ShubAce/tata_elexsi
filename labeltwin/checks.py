"""Rule-level checks named by rule-pack clauses (``check: <name>``) - GS1/UDI, dates, symbol
versions, termbase, approved copy, printed text, CE-marking size, type size and print geometry. Inputs are
the artifact evidence and master data only. Each check returns (status, message, evidence list); every
clause parameter a check needs is read from ``params`` (a test fails on declared-but-unused parameters).
"""
from __future__ import annotations

import re

from . import config as C
from . import copydeck, udi, vision
from .dates import find_dates
from .evidence import Evidence, squash, union
from .masterdata import PhraseNotApproved, add_months
from .textfmt import fmt_list, trunc_words

# Checks that read the label TEXT: on a raster without text layer / OCR they are reported "not checked"
TEXT_CHECKS = {"hri_matches", "date_format", "date_consistency", "termbase", "approved_text", "min_font",
               "symbol_date_format", "text_printed"}

Result = tuple[str, str, list[dict]]


def _ev(msg: str, bbox=None, **data) -> dict:
    return {"message": msg, "bbox_pt": [round(v, 1) for v in bbox] if bbox else None, "data": data}


def _n(n: int, one: str, many: str | None = None) -> str:
    """'1 date', '3 dates' - findings never print 'date(s)'."""
    return f"{n} {one if n == 1 else many or one + 's'}"


def _gs1(ev: Evidence):
    return [b for b in ev.barcodes if b.kind.startswith("GS1") or b.decoded.is_gs1]


def _no_barcode() -> Result:
    return "fail", "no GS1 barcode decoded — check cannot pass", []


def gs1_syntax(ev: Evidence, params: dict) -> Result:
    bcs = _gs1(ev)
    if not bcs:
        return _no_barcode()
    out, bad = [], False
    for b in bcs:
        issues = b.decoded.parse_errors + udi.validate_elements(b.decoded.elements)
        bad |= bool(issues)
        out.append(_ev("; ".join(issues) or "valid GS1 element string", ev.art.to_pt(b.bbox_px),
                       raw=b.decoded.raw.replace(udi.GS, "<GS>"), symbology_id=b.decoded.symbology_identifier))
    return ("fail" if bad else "pass"), ("GS1 syntax errors" if bad else "GS1 element strings valid"), out


def gtin_check_digit(ev: Evidence, params: dict) -> Result:
    bcs = _gs1(ev)
    if not bcs:
        return _no_barcode()
    out, bad = [], False
    for b in bcs:
        issue = udi.gtin_issue(b.decoded.elements)
        bad |= issue is not None
        out.append(_ev(issue or f"GTIN {dict(b.decoded.elements).get('01')} check digit correct", ev.art.to_pt(b.bbox_px)))
    return ("fail" if bad else "pass"), out[0]["message"], out


def _hri_lines(ev: Evidence, b) -> list:
    """Text lines that are the human-readable interpretation of barcode ``b`` (right of or below it)."""
    x0, y0, x1, y1 = ev.art.to_pt(b.bbox_px)
    rx = re.compile(r"\(\d{2,4}\)")
    picked = []
    for ln in ev.art.lines:
        if not rx.search(ln.text):
            continue
        lx0, ly0, lx1, ly1 = ln.bbox
        right = 0 <= lx0 - x1 <= 40 * C.MM and ly0 < y1 + 8 * C.MM and ly1 > y0 - 8 * C.MM
        below = 0 <= ly0 - y1 <= 8 * C.MM and lx1 > x0 - 20 * C.MM and lx0 < x1 + 20 * C.MM
        if right or below:
            picked.append(ln)
    picked.sort(key=lambda l: (l.bbox[1], l.bbox[0]))
    return picked


def _hri_text_for(ev: Evidence, b) -> tuple[str, tuple | None]:
    picked = _hri_lines(ev, b)
    return "".join(l.text.replace(" ", "") for l in picked), union([l.bbox for l in picked])


def hri_matches(ev: Evidence, params: dict) -> Result:
    bcs = _gs1(ev)
    if not bcs:
        return _no_barcode()
    out, bad = [], False
    for b in bcs:
        hri, bb = _hri_text_for(ev, b)
        printed = udi.parse_hri(hri)
        enc = b.decoded.elements
        if not printed:
            bad = True
            out.append(_ev("no human-readable interpretation printed next to the barcode", ev.art.to_pt(b.bbox_px)))
        elif printed != enc:
            bad = True
            pr = dict(printed)
            diff = [(f"({a}) HRI '{pr[a]}' vs encoded '{v}'" if a in pr else f"({a}) encoded '{v}' but not printed")
                    for a, v in enc if pr.get(a) != v]
            extra = [f"({a}) printed but not encoded" for a, _ in printed if a not in dict(enc)]
            out.append(_ev("HRI differs from encoded data: " + "; ".join(diff + extra), union([bb, ev.art.to_pt(b.bbox_px)]),
                           hri=udi.to_hri(printed), encoded=udi.to_hri(enc)))
        else:
            out.append(_ev("HRI equals encoded data", bb, hri=udi.to_hri(printed)))
    return ("fail" if bad else "pass"), out[0]["message"], out


def symbology(ev: Evidence, params: dict) -> Result:
    want = ev.engine_gs1["symbology"][ev.v["pack_level"]]
    kinds = [b.kind for b in ev.barcodes]
    ok = want in kinds
    got = fmt_list(kinds, upper=False, empty="nothing")
    return ("pass" if ok else "fail"), f"expected {want.replace('_', ' ')}, decoded {got.replace('_', ' ')}", []


def quiet_zone(ev: Evidence, params: dict) -> Result:
    bcs = _gs1(ev)
    if not bcs:
        return _no_barcode()
    need = ev.engine_gs1["quiet_zone_modules"]
    out, bad = [], False
    for b in bcs:
        qz = vision.quiet_zone(ev.art, b)
        if not qz.get("evaluable"):
            out.append(_ev("module size unknown — quiet zone not evaluable"))
            continue
        req = need["GS1_128" if "128" in b.kind else "GS1_DATAMATRIX"]
        short = {s: m for s, m in qz["modules"].items() if m < req}
        bad |= bool(short)
        sides = " · ".join(f"{s} {m:.1f}X" for s, m in qz["modules"].items())
        out.append(_ev((f"quiet zone below {req}X: " + " · ".join(f"{s} {m:.1f}X" for s, m in short.items())
                        if short else f"quiet zone at least {req}X on all sides ({sides})"),
                       ev.art.to_pt(b.bbox_px), **qz))
    return ("fail" if bad else "pass"), out[0]["message"], out


def x_dimension(ev: Evidence, params: dict) -> Result:
    """X-dimension (and bar height of linear symbols) against the declared symbol specification."""
    bcs = _gs1(ev)
    if not bcs:
        return _no_barcode()
    spec = ev.engine_gs1.get("symbol_specification", {})
    out, bad, msgs = [], False, []
    for b in bcs:
        sym = "GS1_128" if "128" in b.kind else "GS1_DATAMATRIX"
        sp = spec.get(sym, {})
        mn = sp.get("min_x_mm", ev.engine_gs1["min_x_dimension_mm"])
        if not b.x_px:
            msgs.append(f"{sym.replace('_', ' ')}: X-dimension not measurable")
            bad = True
            continue
        x = b.x_px / ev.art.k / C.MM
        issues = [f"X {x:.3f} mm below the minimum {mn} mm"] if x < mn - 0.005 else []
        if sp.get("max_x_mm") and x > sp["max_x_mm"] + 0.005:
            issues.append(f"X {x:.3f} mm above the maximum {sp['max_x_mm']} mm")
        hh = ""
        if sym == "GS1_128" and sp.get("min_height_mm"):
            h = (b.bbox_px[3] - b.bbox_px[1]) / ev.art.k / C.MM
            hh = f", bar height {h:.1f} mm (min {sp['min_height_mm']} mm)"
            if h < sp["min_height_mm"] - 0.1:
                issues.append(f"bar height {h:.1f} mm below the minimum {sp['min_height_mm']} mm")
        bad |= bool(issues)
        msgs.append(f"{sym.replace('_', ' ')}: " + ("; ".join(issues) if issues else f"X {x:.3f} mm (min {mn} mm){hh}"))
        out.append(_ev(msgs[-1], ev.art.to_pt(b.bbox_px)))
    table = f" — declared table: {spec['table']}" if spec.get("table") else ""
    return ("fail" if bad else "pass"), "; ".join(msgs) + table, out


def udi_matches_master(ev: Evidence, params: dict) -> Result:
    bcs = _gs1(ev)
    if not bcs:
        return _no_barcode()
    rec, pack = ev.rec, ev.v["pack_level"]
    exp = {"01": rec.gtin[pack], "17": udi.yymmdd(rec.expiry_date), "10": rec.lot}
    if pack in ("BOX", "SHIPPER"):
        exp["11"] = udi.yymmdd(rec.mfg_date)
    out, bad = [], False
    for b in bcs:
        got = dict(b.decoded.elements)
        diffs = [(f"({a}) {got[a]} != ERP {v}" if a in got else f"({a}) missing, ERP {v}")
                 for a, v in exp.items() if got.get(a) != v]
        diffs += [f"unexpected AI ({a})" for a in got if a not in exp]
        bad |= bool(diffs)
        out.append(_ev("; ".join(diffs) if diffs else "UDI-DI and production identifiers equal ERP",
                       ev.art.to_pt(b.bbox_px), decoded=udi.to_hri(b.decoded.elements), expected=udi.to_hri(list(exp.items()))))
    return ("fail" if bad else "pass"), out[0]["message"], out


def udi_pi_completeness(ev: Evidence, params: dict) -> Result:
    bcs = _gs1(ev)
    if not bcs:
        return _no_barcode()
    got = dict(bcs[0].decoded.elements)
    miss = []
    for etype, ai in (("lot", "10"), ("use_by_date", "17"), ("manufacture_date", "11")):
        g = ev.glyph_for.get(etype)
        if g and ev.hit(g) and ai not in got:
            miss.append(f"{etype} printed but AI ({ai}) not in UDI")
    return ("fail" if miss else "pass"), "; ".join(miss) or "all printed production identifiers are in the UDI", []


def udi_database_record(ev: Evidence, params: dict) -> Result:
    bcs = _gs1(ev)
    if not bcs:
        return _no_barcode()
    db = params.get("database", "GUDID")
    gtin = dict(bcs[0].decoded.elements).get("01")
    row = ev.md.udi_db.get((db, gtin))
    ok = row is not None and row["status"] == "PUBLISHED"
    return ("pass" if ok else "fail"), f"UDI-DI {gtin} " + (f"published in {db} (simulated extract)" if ok else
                                                             f"not found as published in {db}"), []


def date_format(ev: Evidence, params: dict) -> Result:
    want = params.get("format", "YYYY-MM-DD")
    bad = []
    for ln in ev.art.lines:
        for fmt, d, raw in find_dates(ln.text):
            if fmt != want:
                bad.append(_ev(f"'{raw}' is {fmt}", ln.bbox))
    return ("fail" if bad else "pass"), (f"{_n(len(bad), 'date')} not in {want}" if bad else f"all dates in {want}"), bad


def date_consistency(ev: Evidence, params: dict) -> Result:
    rec, msgs, ok = ev.rec, [], True
    if add_months(rec.mfg_date, rec.shelf_life_months) != rec.expiry_date:
        ok = False
        msgs.append("ERP expiry inconsistent with shelf life")
    bcs = _gs1(ev)
    enc = dict(bcs[0].decoded.elements) if bcs else {}
    for etype, ai, want in (("use_by_date", "17", rec.expiry_date), ("manufacture_date", "11", rec.mfg_date)):
        g = ev.glyph_for.get(etype)
        if not g or not ev.hit(g):
            continue
        f = ev.get(etype)
        printed = f.data.get("parsed")
        if printed and printed != want.isoformat():
            ok = False
            msgs.append(f"{etype} printed {printed} != ERP {want.isoformat()}")
        if ai in enc:
            try:
                d = udi.parse_yymmdd(enc[ai])
            except ValueError:
                d = None
            if printed and d and d.isoformat() != printed:
                ok = False
                msgs.append(f"{etype} printed {printed} != UDI ({ai}) {d.isoformat()}")
    evs = []
    for c in ev.captioned():           # use-by / manufacture dates stated elsewhere on the label (captioned)
        want = rec.expiry_date if c["kind"] == "use_by_date" else rec.mfg_date
        if c["date"] != want:
            ok = False
            msgs.append(f"'{c['caption']} {c['raw']}' stated on the label differs from ERP {want.isoformat()}")
            evs.append(_ev(msgs[-1], c["line"].bbox, printed=c["raw"], expected=want.isoformat()))
    n_cap = len(ev.captioned())
    return (("pass" if ok else "fail"), "; ".join(msgs) or ("dates consistent (label text = UDI = ERP" +
                                                           (f"; {_n(n_cap, 'captioned date')} elsewhere "
                                                            f"{'agrees' if n_cap == 1 else 'agree'})" if n_cap
                                                            else ")")), evs)


def symbol_date_format(ev: Evidence, params: dict) -> Result:
    """EN ISO 15223-1:2021 5.1.3 / 5.1.4: the date next to the date-of-manufacture / use-by symbol is written as
    in ISO 8601 (YYYY-MM-DD, or YYYY-MM). A wrong FORMAT is reported here - not under MDR 23.2(i), which only
    asks for an unambiguous year and month."""
    allowed = tuple(params.get("formats", ["YYYY-MM-DD", "YYYY-MM"]))
    bad, seen = [], []
    for etype, sym in (("use_by_date", "5.1.4"), ("manufacture_date", "5.1.3")):
        g = ev.glyph_for.get(etype)
        if not g or not ev.hit(g):
            continue
        f = ev.get(etype)
        fmt, raw = f.data.get("format"), f.data.get("printed")
        if not fmt:
            continue
        seen.append(f"{sym} {raw}")
        if fmt not in allowed:
            bad.append(_ev(f"date next to the ISO 15223-1 {sym} symbol '{raw}' is {fmt} — ISO 8601 "
                           f"({' or '.join(allowed)}) required", f.bbox, printed=raw, format=fmt))
    if bad:
        return "fail", "; ".join(b["message"] for b in bad), bad
    return "pass", (f"symbol dates in ISO 8601 ({', '.join(seen)})" if seen else
                    "no date next to a date symbol to judge (presence is checked by the element clauses)"), []


def text_printed(ev: Evidence, params: dict) -> Result:
    """LS-001 6.4: every text in the PDF text layer is printed - no covered, white or invisible text. What the
    verifier reads must be what the user sees; hidden text is also removed from the evidence of every clause."""
    hid = ev.art.hidden
    if not hid:
        return "pass", f"all {len(ev.art.spans)} text items of the PDF text layer are printed (confirmed on the pixels)", []
    evs = [_ev(f"'{trunc_words(h['text'], 50)}' — {h['reason']}", h["bbox"], text=h["text"], reason=h["reason"])
           for h in hid[:int(params.get("max_listed", 8))]]
    return "fail", (f"{_n(len(hid), 'text item')} in the PDF text layer {'is' if len(hid) == 1 else 'are'} NOT printed: " +
                    "; ".join(e["message"] for e in evs[:3])), evs


def symbol_versions(ev: Evidence, params: dict) -> Result:
    """Company policy: NEW label versions use the adopted symbol-pack version. An older glyph that the
    regulation still accepts (coexistence window) is reported as a policy deviation, not as a
    regulatory non-compliance."""
    bad = []
    fam = {"ec_rep": "authorised_rep", "eu_rep": "authorised_rep"}
    for h in ev.hits:
        et = fam.get(h.glyph)
        if et and ev.glyph_for.get(et) and h.glyph != ev.glyph_for[et]:
            got, want = h.glyph.upper().replace("_", " "), ev.glyph_for[et].upper().replace("_", " ")
            acc = getattr(ev, "accepted_rep", {}).get(h.glyph) or {}
            legal = (f"; {got} is still accepted by the rule pack" + (f" until {acc['accepted_until']} (date to be "
                                                                       "confirmed by RA)"
                                                                       if acc.get("accepted_until") else "")
                     + " — company policy / rule-pack version deviation, not a regulatory non-compliance") if acc else ""
            bad.append(_ev(f"adopted symbol pack {ev.symbol_pack}: new label versions use {want}; {got} "
                           f"detected{legal}", ev.hit_bbox(h), margin=h.family_margin,
                           detected=h.glyph, required=ev.glyph_for[et]))
    return ("fail" if bad else "pass"), (bad[0]["message"] if bad else
                                         f"all detected symbols match the adopted pack ({ev.symbol_pack})"), bad


def _term_hits(text: str, term: str) -> bool:
    if any(0x3040 <= ord(c) <= 0x9FFF for c in term):
        return squash(term) in squash(text)
    return re.search(r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)", text.casefold()) is not None


def termbase(ev: Evidence, params: dict) -> Result:
    """LS-001 6.2 (company policy): no non-approved term variant; EU rows use the approved term of their language."""
    md = ev.md
    if ev.v["market"] == "EU":
        texts = {lg: r["text"] for lg, r in ev.language_rows().items()}
    elif ev.v["market"] == "US":
        texts = {"en": ev.art.full_text()}
    else:
        texts = {"ja": "\n".join(ln.text for ln in ev.art.lines if any(0x3040 <= ord(c) <= 0x9FFF for c in ln.text))}
    bad = []
    en = texts.get("en", "")
    for tid, t in md.termbase.items():
        for lg, txt in texts.items():
            for fb in t.get("forbidden", {}).get(lg, []):
                if _term_hits(txt, fb):
                    bad.append(_ev(f"[{lg.upper()}] non-approved term '{fb}' (use '{t['approved'][lg]}', {tid})", None,
                                   term=tid, lang=lg))
            if lg != "en" and en and _term_hits(en, t["approved"]["en"]) and lg in t["approved"] \
                    and not _term_hits(txt, t["approved"][lg]):
                bad.append(_ev(f"[{lg.upper()}] approved term '{t['approved'][lg]}' for '{t['concept']}' missing", None,
                               term=tid, lang=lg))
    n = len(md.termbase)
    return ("fail" if bad else "pass"), (bad[0]["message"] if bad else
                                         f"termbase compliant ({n} terms checked in {fmt_list(texts)})"), bad


def _inside(bb, boxes, tol: float = 0.6) -> bool:
    cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
    return any(b[0] - tol <= cx <= b[2] + tol and b[1] - tol <= cy <= b[3] + tol for b in boxes)


def approved_text(ev: Evidence, params: dict) -> Result:
    """LS-001 6.3: every printed word comes from the approved phrase library (approved status, this
    variant's languages) or from master data; variable data is masked and verified by its own clauses.
    EU language rows must be built from the approved phrases of THEIR language."""
    md, v = ev.md, ev.v
    deck = copydeck.build(md, ev.rec, v)
    masked = ev.value_field_boxes()
    rows = ev.language_rows() if v["market"] == "EU" else {}
    in_rows = {id(o) for r in rows.values() for o in r.get("objs", [])}
    hri_lines = {id(ln) for b in ev.barcodes if b.kind.startswith("GS1") or b.decoded.is_gs1 for ln in _hri_lines(ev, b)}
    dates: dict[int, list[str]] = {}           # dates attributed by an APPROVED caption (checked by LS-001 5.2)
    for c in ev.captioned():
        if c["approved_caption"]:
            dates.setdefault(id(c["line"]), []).append(c["raw"])
    bad, checked = [], 0
    for ln in ev.art.lines:
        if id(ln) in in_rows:
            continue
        text = " ".join(sp.text for sp in ln.spans if not _inside(sp.bbox, masked))
        checked += 1
        res = copydeck.residue(text, deck, id(ln) in hri_lines, dates.get(id(ln), ()))
        if res:
            bad.append(_ev(f"'{trunc_words(ln.text, 70)}' is not approved copy", ln.bbox, residue=res))
    for lg, r in rows.items():
        checked += 1
        rd = [d for o in r.get("objs", []) for d in dates.get(id(o), ())]
        res = copydeck.residue(r["text"], copydeck.build(md, ev.rec, v, langs=[lg]), False, rd)
        if res:
            bad.append(_ev(f"[{lg.upper()}] row is not built from the approved {lg.upper()} phrases: "
                           f"'{trunc_words(r['text'], 70)}'", r["bbox"], residue=res, lang=lg))
    if bad:
        return "fail", (f"{_n(len(bad), 'text line')} not from the approved phrase library or master data — "
                        + bad[0]["message"]), bad
    return "pass", f"all {checked} text lines attributed to approved phrases or master data", []


def ce_marking_height(ev: Evidence, params: dict) -> Result:
    """MDR Annex V: CE marking components at least ``min_height_mm`` high, unless the rule pack declares the
    small-scale-device waiver. Measured on the pixels (works without a text layer)."""
    mn = float(params["min_height_mm"])
    tol = float(params.get("measurement_tolerance_mm", 0.1))
    h = ev.hit("ce")
    if not h:
        return "fail", "CE marking not found — height not measurable", []
    bb = ev.hit_bbox(h)
    height = (bb[3] - bb[1]) / C.MM
    ev_ = [_ev(f"CE marking {height:.1f} mm high", bb, height_mm=round(height, 2))]
    if height + tol >= mn:
        return "pass", f"CE marking {height:.1f} mm high (minimum {mn:g} mm)", ev_
    if params.get("small_device_waiver"):
        return "warn", (f"CE marking {height:.1f} mm high — below {mn:g} mm, accepted under the small-scale device "
                        "waiver declared in the rule pack"), ev_
    return "fail", (f"CE marking only {height:.1f} mm high — below the {mn:g} mm minimum (no small-scale device "
                    "waiver declared)"), ev_


def safe_area(ev: Evidence, params: dict) -> Result:
    m = params.get("min_margin_mm", 1.5) * C.MM
    W, H = ev.art.page_w, ev.art.page_h
    bad = [_ev(f"text '{sp.text[:30]}' within {m / C.MM:.1f} mm of the edge or outside the label", sp.bbox)
           for sp in ev.art.spans
           if sp.bbox[0] < m or sp.bbox[1] < m or sp.bbox[2] > W - m or sp.bbox[3] > H - m]
    for bb in vision.ink_near_edges(ev.art, params.get("min_margin_mm", 1.5)):
        pt = ev.art.to_pt(bb)
        if not any(_overlaps(pt, b["bbox_pt"]) for b in bad if b["bbox_pt"]):
            bad.append(_ev("print inside the edge band (non-text)", pt))
    return ("fail" if bad else "pass"), (f"{_n(len(bad), 'item')} outside the safe area" if bad else
                                         "all print inside the safe area"), bad


def _overlaps(a, b, tol: float = 0.4) -> bool:
    return a[0] < b[2] - tol and b[0] < a[2] - tol and a[1] < b[3] - tol and b[1] < a[3] - tol


def overlap(ev: Evidence, params: dict) -> Result:
    bad = []
    lines = ev.art.lines
    for i, a in enumerate(lines):
        for b in lines[i + 1:]:
            if _overlaps(a.bbox, b.bbox, tol=0.6):
                bad.append(_ev(f"text '{a.text[:25]}' overlaps '{b.text[:25]}'", union([a.bbox, b.bbox])))
    objs = [(f"symbol {h.glyph}", ev.hit_bbox(h)) for h in ev.hits] + \
           [(f"barcode {b.kind}", ev.art.to_pt(b.bbox_px)) for b in ev.barcodes]
    for name, bb in objs:
        for ln in lines:
            if _overlaps(bb, ln.bbox, tol=0.6):
                bad.append(_ev(f"{name} overlaps text '{ln.text[:25]}'", union([bb, ln.bbox])))
    for i, (n1, b1) in enumerate(objs):
        for n2, b2 in objs[i + 1:]:
            if _overlaps(b1, b2):
                bad.append(_ev(f"{n1} overlaps {n2}", union([b1, b2])))
    g = ev.art.graphics()
    if g is not None:  # graphics (symbols, barcodes, rules) printed inside text boxes
        for sp in ev.art.spans:
            x0, y0, x1, y1 = ev.art.to_px(sp.bbox)
            n = int((g[y0 + 1:y1 - 1, x0 + 1:x1 - 1] < vision.INK).sum())
            if n > 6:
                bad.append(_ev(f"graphic print inside text '{sp.text[:25]}' ({n} px)", sp.bbox))
    return ("fail" if bad else "pass"), (bad[0]["message"] if bad else "no overlapping elements"), bad


def _cjk(text: str) -> bool:
    return any(0x3040 <= ord(c) <= 0x9FFF for c in text)


def min_font(ev: Evidence, params: dict) -> Result:
    """Tiered minimum type size: warnings, precautions and instructions (phrases of the categories in
    ``warning_categories``; Japanese has its own minimum), other label text, and the label-control / proof line."""
    if ev.art.text_source != "pdf":
        return "warn", "font sizes not measurable without a PDF text layer", []
    mn_ctrl = float(params.get("control_min_pt", params.get("min_pt", 4.5)))
    mn_text = float(params.get("min_pt", 4.5))
    mn_warn, mn_warn_ja = float(params.get("warning_min_pt", mn_text)), float(params.get("warning_min_pt_ja", mn_text))
    cats = set(params.get("warning_categories", []))
    warn_keys = []
    for pid, ph in ev.md.phrases.items():
        if ph.get("category") not in cats:
            continue
        for lg in ph.get("text") or {}:
            try:
                warn_keys.append(squash(ev.phrase_text(pid, lg)))
            except (KeyError, PhraseNotApproved):       # pending drafts are never printed
                continue
    small, tiers = [], {"warning": [], "text": [], "control": []}
    for ln in ev.art.lines:
        key = squash(ln.text)
        ctrl = "LBL-" in ln.text
        warn = not ctrl and any(k and (k in key or (len(key) >= 8 and key in k)) for k in warn_keys)
        for sp in ln.spans:
            need = (mn_ctrl if ctrl else (mn_warn_ja if _cjk(sp.text) else mn_warn) if warn else mn_text)
            tiers["control" if ctrl else "warning" if warn else "text"].append(sp.size)
            if sp.size < need - 0.01:
                small.append(_ev(f"'{trunc_words(sp.text, 30)}' at {sp.size:.2f} pt — "
                                 f"{'warning / instruction' if warn else 'label control' if ctrl else 'text'} minimum "
                                 f"{need:g} pt", sp.bbox))
    if small:
        return "fail", f"{_n(len(small), 'text item')} below the minimum type size — " + small[0]["message"], small
    parts = [f"{name} >= {mn:g} pt{extra} (smallest {min(v):.2f})" for name, mn, extra, v in
             (("warnings / instructions", mn_warn, f", Japanese {mn_warn_ja:g}", tiers["warning"]),
              ("other text", mn_text, "", tiers["text"]), ("label control", mn_ctrl, "", tiers["control"])) if v]
    return "pass", "type sizes: " + "; ".join(parts), []


CHECKS = {f.__name__: f for f in (gs1_syntax, gtin_check_digit, hri_matches, symbology, quiet_zone, x_dimension,
                                  udi_matches_master, udi_pi_completeness, udi_database_record, date_format,
                                  date_consistency, symbol_date_format, symbol_versions, termbase, approved_text,
                                  text_printed, ce_marking_height, safe_area, overlap, min_font)}
