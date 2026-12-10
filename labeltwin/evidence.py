"""Element evidence finders for the blind verifier.

Each finder looks for one label element *in the artifact* (text layer + detected symbols +
decoded barcodes) and compares it with master data (ERP, PLM, RIM, organisations, phrase
library). Finders never see a LabelSpec or Label-BOM. Results are :class:`Finding` objects with
a status, a message and evidence (bounding box in PDF points, decoded values).

* Values are checked wherever they occur: every device characteristic (diameter, length, usable length,
  guidewire in/mm, NP, RBP) and every quantity / shipper breakdown, not just the first statement.
* Dates: the date next to the use-by / manufacture symbol must equal the ERP batch and be unambiguous in year
  and month (MDR 23.2(i)); its ISO 8601 FORMAT is judged by its own clauses (EN ISO 15223-1 5.1.3/5.1.4,
  LS-001 5.1, 21 CFR 801.18). A second, captioned use-by / manufacture date elsewhere on the label that
  conflicts with ERP makes the element fail (two different use-by dates on one label).
* Only printed text is evidence (see :mod:`.artifact`); a required statement that exists in the PDF text
  layer but is not printed is reported as missing, with a hint.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata
from dataclasses import dataclass, field

from . import config as C
from .artifact import Artifact, Line
from .dates import (MANUFACTURE, USE_BY, caption_table, captioned_dates, find_dates,  # noqa: F401
                    year_month_unambiguous)
from .masterdata import PhraseNotApproved
from .specvalues import characteristics, quantities
from .textfmt import fmt_list

LANG_TAGS = {"EN": "en", "DE": "de", "FR": "fr", "IT": "it", "ES": "es"}
# Elements whose evidence comes from pixels / barcodes only (checkable on a raster without OCR); ce_marking
# has a pixel fallback (no print right of the CE marking = notified-body number missing)
PIXEL_ELEMENTS = {"udi_carrier", "ce_marking"}


@dataclass
class Finding:
    element: str
    status: str                      # pass | fail | warn
    message: str
    bbox: tuple | None = None        # PDF points
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"element": self.element, "status": self.status, "message": self.message,
                "bbox_pt": [round(v, 1) for v in self.bbox] if self.bbox else None, "data": self.data}


def squash(text: str) -> str:
    """Comparison key: NFKC, no whitespace, case-folded."""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).casefold()


def union(boxes) -> tuple | None:
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


class Evidence:
    """Memoised element finders over one artifact."""

    def __init__(self, art: Artifact, hits, barcodes, md, variant: dict, glyph_for: dict[str, str]):
        self.art, self.hits, self.barcodes, self.md, self.v = art, hits, barcodes, md, variant
        self.glyph_for = glyph_for                       # element type -> expected glyph (active pack)
        self.rec = md.batch_record(variant["sku"], variant.get("lot"))   # SKU master + job-ticket batch
        self.accepted_rep: dict = {}                     # legally accepted authorised-rep glyphs (rule pack)
        self.clause_params: dict[str, dict] = {}         # element type -> params of the clauses requiring it
        self.today = C.utc_today()
        self.text_ok = art.text_source != "none"         # raster without text layer and without OCR: no text
        self._memo: dict[str, Finding] = {}

    # ------------------------------------------------------------------ geometry helpers
    def hit(self, glyph: str):
        hs = [h for h in self.hits if h.glyph == glyph]
        return max(hs, key=lambda h: h.score) if hs else None

    def hit_bbox(self, h) -> tuple:
        return self.art.to_pt(h.bbox_px)

    def text_right_of(self, bbox, max_dx_mm: float = 30.0) -> tuple[str, tuple] | None:
        x0, y0, x1, y1 = bbox
        cy, h = (y0 + y1) / 2, y1 - y0
        cands = []
        for ln in self.art.lines:
            for sp in ln.spans:
                scy = (sp.bbox[1] + sp.bbox[3]) / 2
                if abs(scy - cy) <= 0.45 * h and -1.0 <= sp.bbox[0] - x1 <= max_dx_mm * C.MM:
                    cands.append(sp)
        if not cands:
            return None
        cands.sort(key=lambda s: s.bbox[0])
        first = cands[0]
        same = [s for s in cands if abs(s.origin[1] - first.origin[1]) < 0.3 * first.size]
        return " ".join(s.text for s in same), union([s.bbox for s in same])

    def block_right_of(self, bbox, max_dx_mm: float = 4.0, max_lines: int = 4) -> list[Line]:
        x0, y0, x1, y1 = bbox
        h = y1 - y0
        out = [ln for ln in self.art.lines if 0 <= ln.bbox[0] - x1 <= max_dx_mm * C.MM
               and y0 - 0.6 * h <= ln.bbox[1] <= y0 + 2.6 * h]
        out.sort(key=lambda l: l.bbox[1])
        if not out:
            return []
        lx = out[0].bbox[0]
        return [l for l in out if abs(l.bbox[0] - lx) < 2.0][:max_lines]

    def value_field_boxes(self) -> list[tuple]:
        """Positions of variable values printed next to their symbols (REF, LOT, dates) and of the notified-body
        number after the CE marking - data fields verified by their own clauses, masked for LS-001 6.3."""
        out = []
        for et in ("catalogue_number", "lot", "use_by_date", "manufacture_date"):
            g = self.glyph_for.get(et)
            h = self.hit(g) if g else None
            tr = self.text_right_of(self.hit_bbox(h)) if h else None
            if tr:
                out.append(tr[1])
        h = self.hit("ce")
        tr = self.text_right_of(self.hit_bbox(h), 12) if h else None
        if tr:
            out.append(tr[1])
        return out

    def lines_matching(self, pattern: str, flags=0) -> list[Line]:
        rx = re.compile(pattern, flags)
        return [ln for ln in self.art.lines if rx.search(ln.text)]

    def find_text(self, needle: str) -> Line | None:
        key = squash(needle)
        for ln in self.art.lines:
            if key and key in squash(ln.text):
                return ln
        return None

    def hidden_hint(self, needle: str | None = None, near: tuple | None = None) -> str:
        """' - present in the PDF text layer but NOT printed (...)' if hidden text matches ``needle`` (squashed
        substring either way) or lies right of / inside ``near`` (a symbol box); else ''."""
        for h in self.art.hidden:
            hit = False
            if needle:
                a, b = squash(needle), squash(h["text"])
                hit = bool(a and b) and (a in b or b in a or a in squash(h["in_span"]))
            if near and not hit:
                x0, y0, x1, y1 = near
                cy = (y0 + y1) / 2
                hit = h["bbox"][1] - 2 <= cy <= h["bbox"][3] + 2 and -1 <= h["bbox"][0] - x1 <= 30 * C.MM
            if hit:
                return f" — '{h['text']}' is in the PDF text layer but NOT printed ({h['reason']})"
        return ""

    def captioned(self) -> list[dict]:
        """Dates elsewhere on the label attributed by a use-by / manufacture caption (memoised)."""
        if "_captioned" not in self.__dict__:
            self._captioned = captioned_dates(self.art.lines, caption_table(self.md))
        return self._captioned

    # ------------------------------------------------------------------ dispatcher
    def get(self, etype: str) -> Finding:
        if etype not in self._memo:
            fn = getattr(self, f"f_{etype}", None)
            pixel_only = (fn is None and etype in self.glyph_for) or etype in PIXEL_ELEMENTS
            if not self.text_ok and not pixel_only:
                self._memo[etype] = Finding(etype, "nc", "not checked — raster without a text layer and no OCR "
                                                         "engine: this element needs the label text")
            elif fn is None and etype in self.glyph_for:
                self._memo[etype] = self.symbol_present(etype)
            elif fn is None:
                self._memo[etype] = Finding(etype, "warn", "no evidence finder for this element (not evaluated)")
            else:
                try:
                    self._memo[etype] = fn()
                except (PhraseNotApproved, KeyError) as exc:   # never crash on an inconsistent phrase library
                    self._memo[etype] = Finding(etype, "fail", f"phrase library inconsistent — {exc}")
        return self._memo[etype]

    def symbol_present(self, etype: str) -> Finding:
        g = self.glyph_for[etype]
        h = self.hit(g)
        if h:
            return Finding(etype, "pass", f"symbol '{g}' detected (match {h.score:.2f})", self.hit_bbox(h),
                           {"glyph": g, "score": h.score})
        return Finding(etype, "fail", f"required symbol '{g}' not found on the artwork")

    def _symbol_value(self, etype: str, expected: str, label: str) -> Finding:
        g = self.glyph_for[etype]
        h = self.hit(g)
        if not h:
            return Finding(etype, "fail", f"{label}: symbol '{g}' not found (value must be preceded by its symbol)")
        bb = self.hit_bbox(h)
        tr = self.text_right_of(bb)
        if not tr:
            return Finding(etype, "fail", f"{label}: no value printed next to the symbol" + self.hidden_hint(near=bb), bb)
        txt, tbb = tr
        ok = squash(txt) == squash(expected)
        return Finding(etype, "pass" if ok else "fail",
                       f"{label} '{txt}'" + ("" if ok else f" differs from master data '{expected}'"),
                       union([bb, tbb]), {"printed": txt, "expected": expected, "symbol_score": h.score})

    def _date_value(self, etype: str, expected: dt.date, label: str) -> Finding:
        """The date next to its ISO 15223-1 symbol: equal to the ERP batch and unambiguous in year and month.
        The ISO 8601 format itself is judged by the format clauses (the data carries ``format``)."""
        g = self.glyph_for[etype]
        h = self.hit(g)
        if not h:
            return Finding(etype, "fail", f"{label}: symbol '{g}' not found")
        bb = self.hit_bbox(h)
        tr = self.text_right_of(bb)
        if not tr:
            return Finding(etype, "fail", f"{label}: no date printed next to the symbol" + self.hidden_hint(near=bb), bb)
        txt, tbb = tr
        dates = find_dates(txt)
        if not dates:
            return Finding(etype, "fail", f"{label}: '{txt}' is not a recognisable date", union([bb, tbb]))
        fmt, d, raw = dates[0]
        data = {"printed": raw, "format": fmt, "parsed": d.isoformat() if d else None, "expected": expected.isoformat(),
                "iso": fmt == "YYYY-MM-DD"}
        box = union([bb, tbb])
        if not year_month_unambiguous(fmt, raw):
            return Finding(etype, "fail", f"{label} {raw} is ambiguous ({fmt}: day and month can be swapped) — year "
                                          "and month must be unambiguous", box, data)
        if d != expected:
            return Finding(etype, "fail", f"{label} {raw} differs from ERP {expected.isoformat()}", box, data)
        kind = USE_BY if etype == "use_by_date" else MANUFACTURE
        clash = [c for c in self.captioned() if c["kind"] == kind and c["date"] != expected]
        if clash:
            c = clash[0]
            data["conflicting"] = [x["raw"] for x in clash]
            return Finding(etype, "fail", f"{label} {raw} next to the symbol, but the label also states "
                                          f"'{c['caption']} {c['raw']}' — conflicts with ERP {expected.isoformat()}",
                           union([box, c["line"].bbox]), data)
        how = "" if fmt == "YYYY-MM-DD" else f" (printed as {fmt}: year and month unambiguous; format judged separately)"
        return Finding(etype, "pass", f"{label} {raw} equals ERP batch record" + how, box, data)

    # ------------------------------------------------------------------ element finders
    def f_device_name(self):
        name = self.md.plm["trade_name"]
        ln = next((l for l in self.art.lines if squash(name) == squash(l.text)), None) or self.find_text(name)
        return Finding("device_name", "pass" if ln else "fail",
                       f"device name '{name}'" + (" found" if ln else " not found"), ln.bbox if ln else None)

    def f_jp_sales_name(self):
        name = self.md.rim["JP"]["sales_name_ja"]
        ln = self.find_text(name)
        return Finding("jp_sales_name", "pass" if ln else "fail",
                       f"販売名 '{name}'" + (" found" if ln else " not found"), ln.bbox if ln else None)

    def f_device_description(self):
        res, boxes, missing = {}, [], []
        rows = self.language_rows()
        for lg in self.v["languages"]:
            want = self.md.phrase("PH-DEV-DESC", lg)
            where = rows.get(lg, {}).get("text", "") if self.v["market"] == "EU" else self.art.full_text()
            ok = squash(want) in squash(where)
            res[lg] = ok
            if ok and self.v["market"] == "EU":
                boxes.append(rows[lg]["bbox"])
            elif ok:
                ln = self.find_text(want)
                boxes.append(ln.bbox if ln else None)
            if not ok:
                missing.append(lg)
        if missing:
            return Finding("device_description", "fail", f"approved device description missing or altered for "
                                                         f"{fmt_list(missing)}", union(boxes), {"per_language": res})
        return Finding("device_description", "pass", f"approved description present in {fmt_list(res)}", union(boxes),
                       {"per_language": res})

    def f_device_size(self):
        """Every device characteristic on the label (all occurrences, all markets) against ERP / PLM."""
        t = self.md.plm["technical"]
        exp = {"diameter_mm": self.rec.diameter_mm, "length_mm": self.rec.length_mm,
               "usable_length_cm": t["usable_length_cm"], "gw_in": t["guidewire_max_in"], "gw_mm": t["guidewire_max_mm"],
               "np_atm": t["nominal_pressure_atm"], "rbp_atm": t["rated_burst_pressure_atm"]}
        r = characteristics(self.art.lines, exp, self.v["market"] == "JP")
        data = {"found": r["found"], "expected": {k: str(v) for k, v in exp.items()}}
        box = union(r["boxes"][:4])
        if r["ok"]:
            return Finding("device_size", "pass", f"size {exp['diameter_mm']} x {exp['length_mm']} mm, usable length "
                                                  f"{exp['usable_length_cm']} cm, guidewire {exp['gw_in']} in "
                                                  f"({exp['gw_mm']} mm), NP {exp['np_atm']} atm, RBP {exp['rbp_atm']} "
                                                  "atm — every occurrence equals ERP / PLM", box, data)
        parts = [f"{p} differs from master data" for p in r["problems"]]
        if r["missing"]:
            parts.append("not stated: " + ", ".join(r["missing"]))
        return Finding("device_size", "fail", "device characteristics: " + "; ".join(parts),
                       union(r["bad_boxes"][:4]) or box, data)

    def f_catalogue_number(self):
        return self._symbol_value("catalogue_number", self.rec.ref, "REF")

    def f_quantity(self):
        """Every quantity statement and, on shippers, the breakdown (boxes x units per box) against ERP."""
        q = self.md.quantity(self.v["sku"], self.v["pack_level"])
        r = quantities(self.art.lines, q, self.v["market"] == "JP")
        box = union(r["boxes"][:3])
        data = {"printed": r["stated"], "breakdowns": [list(b) for b in r["breakdowns"]], "expected": q}
        if not r["stated"]:
            return Finding("quantity", "fail", "quantity statement not found" + self.hidden_hint("QTY"), None, data)
        if r["problems"]:
            return Finding("quantity", "fail", "; ".join(r["problems"]), box, data)
        extra = (f" ({q['boxes']} boxes × {q['per_box']} units, as in ERP)" if "boxes" in q else "")
        return Finding("quantity", "pass", f"quantity {q['qty']}{extra}", box, data)

    def _org_block(self, etype: str, glyphs: list[str], name: str, address_parts: list[str]) -> Finding:
        h = next((self.hit(g) for g in glyphs if self.hit(g)), None)
        if not h:
            return Finding(etype, "fail", f"symbol {glyphs[0]} not found next to '{name}'")
        bb = self.hit_bbox(h)
        block = self.block_right_of(bb)
        text = " ".join(l.text for l in block)
        miss = [p for p in [name] + address_parts if squash(p) not in squash(text)]
        status = "pass" if not miss else "fail"
        return Finding(etype, status, f"{name}: " + ("name and address next to symbol" if not miss else
                                                     "missing " + ", ".join(f"'{m}'" for m in miss)),
                       union([bb] + [l.bbox for l in block]), {"glyph": h.glyph, "score": h.score, "text": text})

    def f_manufacturer(self):
        m = self.md.orgs["manufacturer"]
        if self.v["market"] == "JP":
            return self._org_block("manufacturer", ["manufacturer"], m["name"], ["Minneapolis", "USA"])
        return self._org_block("manufacturer", ["manufacturer"], m["name"],
                               [m["address_lines"][0], "Minneapolis, MN 55401", "USA"])

    def f_authorised_rep(self):
        """Regulatory view: name + address next to an authorised-representative symbol that the rule pack
        accepts. During the EU coexistence window both EC REP (ISO 15223-1:2021) and EU REP (Amd 1:2025)
        are legally acceptable; which one a NEW label version must use is company policy (LS-001 6.1)."""
        ar = self.md.orgs["eu_authorised_representative"]
        f = self._org_block("authorised_rep", ["ec_rep", "eu_rep"], ar["name"], ar["address_lines"][:2] + ["Germany"])
        want = self.glyph_for["authorised_rep"]
        got = f.data.get("glyph")
        f.data["expected_glyph"] = want
        if not got or got == want:
            return f
        name = got.upper().replace("_", " ")
        acc = self.accepted_rep.get(got)
        until = acc.get("accepted_until") if acc else None
        gone = acc.get("withdrawn_from") if acc else None
        if acc and (until is None or self.today <= dt.date.fromisoformat(str(until))):
            f.message += (f"; {name} symbol ({acc.get('pack', 'other pack version')}) is still accepted"
                          + (f" until {until}" if until else "") + f" — {acc.get('basis', 'rule pack')}")
            f.data["coexistence"] = {"glyph": got, "accepted_until": until, "withdrawn_from": gone,
                                     "basis": acc.get("basis")}
        elif f.status == "pass":
            f.status = "fail"
            f.message = (f"authorised-representative symbol {name}: its standard no longer gives a presumption of "
                         "conformity" + (f" (reference withdrawn from {gone})" if gone else
                                         f" (coexistence ended {until})" if until else "")
                         + " — the rule pack does not accept it without an RA justification")
        return f

    def f_lot(self):
        return self._symbol_value("lot", self.rec.lot, "LOT")

    def f_use_by_date(self):
        return self._date_value("use_by_date", self.rec.expiry_date, "Use-by date")

    def f_manufacture_date(self):
        return self._date_value("manufacture_date", self.rec.mfg_date, "Date of manufacture")

    def f_ce_marking(self):
        h = self.hit("ce")
        rim = self.md.rim["EU"]
        nb = rim["notified_body_number"]
        # as the findings print it: "NB 0000, fictitious" (the PoC's notified-body number is not a real one)
        nb_text = f"NB {nb}" + (", fictitious" if "fictitious" in str(rim.get("notified_body_note") or "").lower() else "")
        if not h:
            return Finding("ce_marking", "fail", "CE marking not found")
        bb = self.hit_bbox(h)
        height_mm = (bb[3] - bb[1]) / C.MM
        if not self.text_ok:                  # raster without text: is there ANY print right of the CE marking?
            ink = self.ink_right_of(bb, 12)
            if not ink:
                return Finding("ce_marking", "fail", f"nothing printed right of the CE marking — notified-body number "
                                                     f"missing (pixel check; expected {nb_text})", bb,
                               {"height_mm": round(height_mm, 2), "method": "pixels"})
            return Finding("ce_marking", "nc", "print found right of the CE marking, but the notified-body number "
                                               "cannot be read without a text layer (not checked)", bb)
        tr = self.text_right_of(bb, 12)
        got = tr[0] if tr else None
        ok = got is not None and squash(got) == squash(nb)
        if ok:
            msg = f"CE marking followed by notified body {got} ({height_mm:.1f} mm high)"
        elif got is None:
            msg = f"notified-body number missing next to the CE marking (expected {nb_text})" + self.hidden_hint(near=bb)
        else:
            msg = f"notified-body number next to the CE marking is '{got}', expected {nb_text}"
        return Finding("ce_marking", "pass" if ok else "fail", msg,
                       union([bb, tr[1] if tr else None]), {"nb_printed": got, "nb_expected": nb,
                                                            "height_mm": round(height_mm, 2)})

    def ink_right_of(self, bbox, max_dx_mm: float) -> bool:
        """Any print within ``max_dx_mm`` right of ``bbox`` (same height band) - pixel evidence only."""
        k = self.art.k
        x0, y0 = int(bbox[2] * k) + 3, int(bbox[1] * k)
        x1, y1 = int((bbox[2] + max_dx_mm * C.MM) * k), int(bbox[3] * k)
        band = self.art.gray[y0:y1, x0:min(x1, self.art.gray.shape[1])]
        return bool(band.size) and int((band < 140).sum()) >= 12

    def f_rx_only(self):
        lns = self.lines_matching(r"^(Rx|℞)\s+only$", re.I) or self.lines_matching(r"\b(Rx|℞)\s+only\b", re.I)
        return Finding("rx_only", "pass" if lns else "fail", "'Rx only' statement " + ("found" if lns else "missing"
                       + self.hidden_hint("Rx only")), lns[0].bbox if lns else None)

    def f_udi_carrier(self):
        gs1 = [b for b in self.barcodes if b.kind.startswith("GS1")]
        if not gs1:
            return Finding("udi_carrier", "fail", "no GS1 barcode (UDI carrier) could be decoded")
        b = gs1[0]
        return Finding("udi_carrier", "pass", f"{b.kind} decoded: {b.decoded.text_hri}", self.art.to_pt(b.bbox_px),
                       {"hri": b.decoded.text_hri})

    def f_label_control(self):
        lns = self.lines_matching(r"LBL-PB-\d{4}-(US|EU|JP)-[UBS]")
        if not lns:
            return Finding("label_control", "fail", "label control number not found")
        got = re.search(r"LBL-PB-\d{4}-(US|EU|JP)-[UBS]", lns[0].text).group(0)
        ok = got == self.v["label_part_no"]
        return Finding("label_control", "pass" if ok else "fail",
                       f"label control number {got}" + ("" if ok else f" != expected {self.v['label_part_no']}"),
                       lns[0].bbox)

    def f_language_coverage(self):
        langs = self.clause_params.get("language_coverage", {}).get("languages") or self.v["languages"]
        if self.v["market"] == "EU":
            rows = self.language_rows()
            miss = [l for l in langs if l not in rows]
            return Finding("language_coverage", "pass" if not miss else "fail",
                           f"language blocks {fmt_list(sorted(rows))}" + (f"; missing {fmt_list(miss)}" if miss else ""),
                           union([r["bbox"] for r in rows.values()]), {"found": sorted(rows), "required": list(langs)})
        if self.v["market"] == "JP":
            ok = any(any(0x3040 <= ord(c) <= 0x9FFF for c in ln.text) for ln in self.art.lines)
            return Finding("language_coverage", "pass" if ok else "fail", "Japanese text " + ("present" if ok else "missing"))
        ok = self.find_text(self.md.phrase("PH-DEV-DESC", "en")) is not None
        return Finding("language_coverage", "pass" if ok else "fail", "English statements " + ("present" if ok else "missing"))

    def phrase_text(self, pid: str, lang: str) -> str:
        """Approved phrase text with placeholders filled from PLM master data (e.g. {rbp})."""
        t = self.md.plm["technical"]
        values = {"rbp": t["rated_burst_pressure_atm"], "np": t["nominal_pressure_atm"],
                  "gw_in": t["guidewire_max_in"], "gw_mm": t["guidewire_max_mm"]}
        text = self.md.phrase(pid, lang)
        try:
            return text.format(**values) if "{" in text else text
        except (KeyError, IndexError, ValueError):
            return text

    def f_warning_rbp(self):
        miss, boxes = [], []
        for lg in self.v["languages"]:
            ln = self.find_text(self.phrase_text("PH-WARN-RBP", lg))
            (boxes.append(ln.bbox) if ln else miss.append(lg))
        hint = self.hidden_hint(self.phrase_text("PH-WARN-RBP", miss[0])) if miss else ""
        return Finding("warning_rbp", "pass" if not miss else "fail",
                       "RBP warning present" if not miss else f"RBP warning missing or altered for {fmt_list(miss)}"
                       + hint, union(boxes))

    def _jp_text(self, etype: str, needle: str) -> Finding:
        ln = self.find_text(needle)
        return Finding(etype, "pass" if ln else "fail", f"'{needle}' " + ("found" if ln else "not found"
                                                                          + self.hidden_hint(needle)),
                       ln.bbox if ln else None)

    def f_jp_classification(self):
        return self._jp_text("jp_classification", self.md.phrase("PH-JP-HCMD", "ja"))

    def f_jp_approval_number(self):
        return self._jp_text("jp_approval_number", f"承認番号 {self.md.rim['JP']['approval_number']}")

    def f_jp_mah(self):
        mah = self.md.orgs["jp_marketing_authorisation_holder"]
        a, b = self.find_text(mah["name_ja"]), self.find_text(mah["address_ja"])
        ok = a is not None and b is not None and self.find_text("製造販売業者") is not None
        return Finding("jp_mah", "pass" if ok else "fail", "MAH name and address " + ("found" if ok else "incomplete"),
                       union([a.bbox if a else None, b.bbox if b else None]))

    def f_jp_sterile_statement(self):
        return self._jp_text("jp_sterile_statement", self.md.phrase("PH-JP-STERILE", "ja"))

    def f_jp_single_use_statement(self):
        return self._jp_text("jp_single_use_statement", self.md.phrase("PH-JP-NO-REUSE", "ja"))

    def f_jp_storage_statement(self):
        return self._jp_text("jp_storage_statement", self.md.phrase("PH-JP-STORAGE", "ja"))

    def f_jp_eifu_statement(self):
        return self._jp_text("jp_eifu_statement", self.md.phrase("PH-JP-EIFU", "ja"))

    # ------------------------------------------------------------------ language rows (EU)
    def language_rows(self) -> dict[str, dict]:
        if "_rows" in self.__dict__:
            return self._rows
        rows: dict[str, dict] = {}
        lines = self.art.lines
        for i, ln in enumerate(lines):
            first = ln.spans[0].text.split(" ")[0] if ln.spans else ""
            if first in LANG_TAGS and len(ln.spans[0].text) <= 3:
                lg = LANG_TAGS[first]
                text_x = ln.spans[1].bbox[0] if len(ln.spans) > 1 else ln.bbox[0]
                body = [ln.text[len(first):].strip()]
                boxes = [ln.bbox]
                objs = [ln]
                for nxt in lines[i + 1:]:
                    if abs(nxt.bbox[0] - text_x) < 1.5 and 0 < nxt.bbox[1] - boxes[-1][1] < 2.2 * ln.size:
                        body.append(nxt.text)
                        boxes.append(nxt.bbox)
                        objs.append(nxt)
                    elif nxt.bbox[1] - boxes[-1][1] >= 2.2 * ln.size:
                        break
                rows[lg] = {"text": " ".join(body), "lines": body, "bbox": union(boxes), "objs": objs}
        self._rows = rows
        return rows
