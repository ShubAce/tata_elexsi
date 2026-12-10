"""Label compiler: master data + active rule packs + phrase/symbol libraries -> LabelSpec -> PDF/PNG + Label-BOM.

A *LabelSpec* is the complete, deterministic description of one label version:
``elements`` (semantic content with full provenance) and ``blocks`` (what is printed in each
template slot). The renderer only reads ``blocks``; the seeded-defect evaluation mutates
``blocks`` before rendering to simulate human artwork errors. The *Label-BOM* lists every
element with its value, source record, clause references, symbol (id + pack version), phrase
(id + language + version), risk controls, content approval status and a content hash.
"""
from __future__ import annotations

from . import config as C
from . import layout as L
from . import masterdata, render, udi
from .masterdata import MasterData, src_id
from .rules import RuleEngine, resolve_symbol

SYMBOL_ROW = ["sterile_state", "sterile_barrier", "do_not_resterilize", "single_use", "package_damaged", "keep_dry",
              "keep_away_from_sunlight", "ifu_reference", "caution", "md_symbol"]
OPTIONAL_SYMBOLS = {"sterile_barrier"}      # printed only where a rule pack requires it (EU sterile packaging)
CAPTION_MARKETS = {("US", "BOX"): "en", ("JP", "BOX"): "ja"}
VIRTUAL_ELEMENTS = {"language_coverage"}


class CompileError(Exception):
    """A required element could not be produced (missing data, phrase or template slot)."""


class _SpecBuilder:
    def __init__(self, md: MasterData, eng: RuleEngine, vid: str, version: str, symbol_pack: str | None,
                 lot: str | None = None, extra_warnings: list[str] | None = None):
        self.md, self.eng, self.vid, self.version = md, eng, vid, version
        self.extra_warnings = list(extra_warnings or [])    # preview of newly authored warning phrases
        self.info = md.variant_info(vid)
        self.sku, self.market, self.pack = self.info["sku"], self.info["market"], self.info["pack_level"]
        self.rec = md.batch_record(self.sku, lot)          # SKU master + the batch named by the print job
        self.req = eng.requirements(vid)
        self.symbol_pack = symbol_pack or eng.symbol_pack(self.market)
        self.elements: dict[str, dict] = {}
        self.blocks: dict[str, dict] = {}
        self.text_lang = {"US": "en", "EU": "xx", "JP": "ja"}[self.market]

    # -------------------------------------------------------------- element helpers
    def el(self, eid: str, etype: str, value, rendered, sources, phrase=None, symbol=None,
           approval="released master data") -> str:
        idx = {c.id: c for c in self.req.applicable}
        clauses = [{"id": cid, "ref": idx[cid].ref, "pack": f"{idx[cid].pack}@{idx[cid].pack_version}"}
                   for cid in self.req.elements.get(etype, [])]
        self.elements[eid] = {
            "element_id": eid, "type": etype, "value": value, "rendered": rendered,
            "sources": sources, "clauses": clauses,
            "risk_controls": self.req.risk_controls.get(etype, []), "symbol": symbol, "phrase": phrase,
            "approval_status": approval}
        return eid

    def phrase(self, pid: str, lang: str, **fmt) -> tuple[str, dict]:
        try:
            text = self.md.phrase(pid, lang)
        except KeyError as exc:
            raise CompileError(str(exc)) from exc
        if fmt:
            text = text.format(**fmt)
        ref = {"id": pid, "lang": lang, "version": self.md.phrases[pid].get("version", 1),
               "library": self.md.phrase_meta["library_id"], "status": self.md.phrase_status(pid, lang)}
        return text, ref

    def symbol(self, etype: str) -> dict:
        sid = self.eng.symbol_packs["element_symbols"][etype]
        d = resolve_symbol(self.eng.symbol_packs, self.symbol_pack, sid)
        return {"symbol_id": f"ISO 15223-1 {sid}", "ref": sid, "glyph": d["glyph"], "title": d["title"],
                "pack": self.symbol_pack, "defined_in": d["defined_in"]}

    def erp(self, fld: str) -> str:
        return self.rec.src(fld)

    # -------------------------------------------------------------- content
    def build(self) -> dict:
        md, rec, plm, rim = self.md, self.rec, self.md.plm, self.md.rim
        lang = self.text_lang
        plm_src = lambda f: src_id("PLM", "plm_spec.json", plm["record_id"], f)  # noqa: E731
        rim_src = lambda f: src_id("RIM", "rim_registrations.yaml", rim["record_id"], f)  # noqa: E731
        org_src = lambda f: src_id("MDM", "organisations.yaml", md.orgs["record_id"], f)  # noqa: E731

        # identification -------------------------------------------------------
        name = plm["trade_name"]
        self.blocks["device_name"] = {"kind": "text", "lines": [name], "element_ids": [
            self.el("device_name", "device_name", name, name, [plm_src("trade_name")])]}
        if self.market == "JP":
            jn = rim["JP"]["sales_name_ja"]
            self.blocks["jp_sales_name"] = {"kind": "text", "lines": [jn], "element_ids": [
                self.el("jp_sales_name", "jp_sales_name", jn, jn, [rim_src("JP.sales_name_ja")])]}
        tech = plm["technical"]
        l1, p1 = self.phrase("PH-SPEC-LINE", lang, diameter=rec.diameter_mm, length=rec.length_mm,
                             usable_length=tech["usable_length_cm"])
        l2, p2 = self.phrase("PH-PRESSURE-LINE", lang, gw_in=tech["guidewire_max_in"], gw_mm=tech["guidewire_max_mm"],
                             np=tech["nominal_pressure_atm"], rbp=tech["rated_burst_pressure_atm"])
        self.blocks["device_size"] = {"kind": "text", "lines": [l1, l2], "element_ids": [
            self.el("device_size", "device_size", {"diameter_mm": rec.diameter_mm, "length_mm": rec.length_mm,
                    "usable_length_cm": tech["usable_length_cm"], "rbp_atm": tech["rated_burst_pressure_atm"]},
                    f"{l1} | {l2}", [self.erp("balloon_diameter_mm"), self.erp("balloon_length_mm"),
                                     plm_src("technical.usable_length_cm"),
                                     plm_src("technical.rated_burst_pressure_atm")],
                    phrase=[p1, p2])]}
        sym = self.symbol("catalogue_number")
        self.blocks["catalogue_number"] = {"kind": "symbol_value", "glyph": sym["glyph"], "value": rec.ref,
                                           "element_ids": [self.el("catalogue_number", "catalogue_number", rec.ref,
                                                                rec.ref, [self.erp("ref")], symbol=sym)]}
        q = md.quantity(self.sku, self.pack)
        qp = "PH-QTY-SHIPPER" if self.pack == "SHIPPER" else "PH-QTY"
        qtxt, qref = self.phrase(qp, lang, **q)
        qsrc = {"UNIT": [plm_src("packaging.UNIT.contains_units")], "BOX": [self.erp("units_per_box")],
                "SHIPPER": [self.erp("units_per_box"), self.erp("boxes_per_shipper")]}[self.pack]
        self.blocks["quantity"] = {"kind": "text", "lines": [qtxt], "element_ids": [
            self.el("quantity", "quantity", q["qty"], qtxt, qsrc, phrase=qref)]}

        # language content ------------------------------------------------------
        langs = md.markets[self.market]["languages"]
        if self.market == "EU":
            rows = []
            for lg in langs:
                d, dref = self.phrase("PH-DEV-DESC", lg)
                ids = [self.el(f"device_description.{lg}", "device_description", d, d, [plm_src("device_type")], phrase=dref)]
                lines = [d]
                if self.pack == "BOX":
                    w, wref, wsrc = self._warn_rbp(lg)
                    ids.append(self.el(f"warning_rbp.{lg}", "warning_rbp", w, w, wsrc, phrase=wref))
                    lines.append(w)
                for pid in self.extra_warnings:
                    w, wref = self.phrase(pid, lg)
                    ids.append(self.el(f"{pid}.{lg}", "authored_warning", w, w, [f"PHR:phrase_drafts.yaml#{pid}/{lg}"],
                                       phrase=wref, approval=wref["status"]))
                    lines.append(w)
                rows.append({"tag": lg.upper(), "lang": lg, "lines": lines, "element_ids": ids})
            self.blocks["lang_block"] = {"kind": "multilang", "rows": rows,
                                         "element_ids": [e for r in rows for e in r["element_ids"]]}
        elif self.market == "US":
            d, dref = self.phrase("PH-DEV-DESC", "en")
            self.blocks["description"] = {"kind": "text", "lines": [d], "element_ids": [
                self.el("device_description.en", "device_description", d, d, [plm_src("device_type")], phrase=dref)]}
            rx, rxref = self.phrase("PH-RX-ONLY", "en")
            self.blocks["rx_only"] = {"kind": "text", "lines": [rx], "element_ids": [
                self.el("rx_only", "rx_only", rx, rx, [plm_src("prescription_device")], phrase=rxref)]}
            if self.pack == "BOX":
                w, wref, wsrc = self._warn_rbp("en")
                self.blocks["warning"] = {"kind": "text", "lines": [w], "element_ids": [
                    self.el("warning_rbp.en", "warning_rbp", w, w, wsrc, phrase=wref)]}
            self._extra_warning_block("en")
        else:
            self._jp_statements(rim_src, plm_src)

        # traceability: lot / dates -----------------------------------------------
        for etype, val, fld in (("lot", rec.lot, "lot"), ("use_by_date", rec.expiry_date.isoformat(), "expiry_date")):
            sym = self.symbol(etype)
            srcs = [self.erp(fld)] if fld == "lot" else [self.erp("mfg_date"), self.erp("shelf_life_months")]
            self.blocks[etype] = {"kind": "symbol_value", "glyph": sym["glyph"], "value": val,
                                  "element_ids": [self.el(etype, etype, val, val, srcs, symbol=sym)]}
        if self.pack in ("BOX", "SHIPPER") or "manufacture_date" in self.req.elements:
            sym = self.symbol("manufacture_date")
            val = rec.mfg_date.isoformat()
            self.blocks["manufacture_date"] = {"kind": "symbol_value", "glyph": sym["glyph"], "value": val,
                                               "element_ids": [self.el("manufacture_date", "manufacture_date", val, val,
                                                                    [self.erp("mfg_date")], symbol=sym)]}

        # symbol row --------------------------------------------------------------
        glyphs, captions, ids = [], [], []
        cap_lang = CAPTION_MARKETS.get((self.market, self.pack))
        for etype in SYMBOL_ROW:
            if etype in OPTIONAL_SYMBOLS and etype not in self.req.elements:
                continue
            sym = self.symbol(etype)
            glyphs.append(sym["glyph"])
            pref = None
            if cap_lang:
                ctext, pref = self.phrase(f"PH-SYM-{sym['ref']}", cap_lang)
                captions.append(ctext)
            ids.append(self.el(etype, etype, sym["title"], sym["glyph"], [plm_src(_plm_field(etype))],
                               phrase=pref, symbol=sym))
        self.blocks["symbols"] = {"kind": "symbol_row", "glyphs": glyphs, "element_ids": ids,
                                  **({"captions": captions} if captions else {})}

        # organisations -------------------------------------------------------------
        mfr = md.orgs["manufacturer"]
        sym = self.symbol("manufacturer")
        if self.market == "JP":
            jl, _ = self.phrase("PH-JP-FOREIGN-MFR", "ja")
            lines = [f"{jl}：{mfr['name']}", ", ".join(mfr["address_lines"])]
        else:
            lines = [mfr["name"], mfr["address_lines"][0], f"{mfr['address_lines'][1]}, {mfr['address_lines'][2]}"]
        self.blocks["manufacturer"] = {"kind": "symbol_text", "glyph": sym["glyph"], "lines": lines, "element_ids": [
            self.el("manufacturer", "manufacturer", mfr["name"], " / ".join(lines),
                    [org_src("manufacturer.name"), org_src("manufacturer.address_lines")], symbol=sym)]}
        if "authorised_rep" in self.req.elements:
            ar = md.orgs["eu_authorised_representative"]
            sym = self.symbol("authorised_rep")
            lines = [ar["name"], ar["address_lines"][0], f"{ar['address_lines'][1]}, {ar['address_lines'][2]}"]
            self.blocks["authorised_rep"] = {"kind": "symbol_text", "glyph": sym["glyph"], "lines": lines, "element_ids": [
                self.el("authorised_rep", "authorised_rep", ar["name"], " / ".join(lines),
                        [org_src("eu_authorised_representative.name"),
                         org_src("eu_authorised_representative.address_lines")], symbol=sym)]}
        if self.market == "JP":
            mah = md.orgs["jp_marketing_authorisation_holder"]
            ml, mref = self.phrase("PH-JP-MAH", "ja")
            lines = [f"{ml}：{mah['name_ja']}", mah["address_ja"]]
            self.blocks["jp_mah"] = {"kind": "text", "lines": lines, "element_ids": [
                self.el("jp_mah", "jp_mah", mah["name_ja"], " / ".join(lines),
                        [org_src("jp_marketing_authorisation_holder.name_ja"),
                         org_src("jp_marketing_authorisation_holder.address_ja")], phrase=mref)]}
        if "ce_marking" in self.req.elements:
            nb = rim["EU"]["notified_body_number"]
            self.blocks["ce_marking"] = {"kind": "ce_mark", "nb": nb, "element_ids": [
                self.el("ce_marking", "ce_marking", f"CE {nb}", f"CE {nb}", [rim_src("EU.notified_body_number")],
                        symbol={"symbol_id": "CE marking (Reg. (EC) 765/2008 Annex II; MDR Annex V)", "glyph": "ce"})]}

        # UDI -----------------------------------------------------------------------------
        self._udi()
        # label control + virtual elements -----------------------------------------------------
        lc = f"{self.info['label_part_no']} · {self.version} · " + self.phrase("PH-SPECIMEN", "en")[0]
        self.blocks["label_control"] = {"kind": "text", "lines": [lc], "element_ids": [
            self.el("label_control", "label_control", self.info["label_part_no"], lc,
                    [src_id("ERP", "erp_label_stock.csv", self.vid, "label_part_no")])]}
        self.el("language_coverage", "language_coverage", langs, ", ".join(langs),
                [src_id("CFG", "markets.yaml", self.market, "languages")])
        return self._finish()

    def _jp_statements(self, rim_src, plm_src) -> None:
        rim = self.md.rim
        parts = []
        t, r = self.phrase("PH-JP-HCMD", "ja")
        parts.append((t, self.el("jp_classification", "jp_classification", t, t, [rim_src("JP.classification_ja")], phrase=r)))
        lab, r = self.phrase("PH-JP-APPROVAL", "ja")
        an = rim["JP"]["approval_number"]
        parts.append((f"{lab} {an}", self.el("jp_approval_number", "jp_approval_number", an, f"{lab} {an}",
                                                [rim_src("JP.approval_number")], phrase=r)))
        d, r = self.phrase("PH-DEV-DESC", "ja")
        parts.append((d, self.el("device_description.ja", "device_description", d, d, [plm_src("device_type")], phrase=r)))
        s1, r1 = self.phrase("PH-JP-STERILE", "ja")
        s2, r2 = self.phrase("PH-JP-NO-REUSE", "ja")
        self.el("jp_sterile_statement", "jp_sterile_statement", s1, s1, [plm_src("sterilization_method")], phrase=r1)
        self.el("jp_single_use_statement", "jp_single_use_statement", s2, s2, [plm_src("single_use")], phrase=r2)
        parts.append((f"{s1}　{s2}", "jp_sterile_statement"))
        st, r = self.phrase("PH-JP-STORAGE", "ja")
        parts.append((st, self.el("jp_storage_statement", "jp_storage_statement", st, st, [plm_src("storage")], phrase=r)))
        ei, r = self.phrase("PH-JP-EIFU", "ja")
        parts.append((ei, self.el("jp_eifu_statement", "jp_eifu_statement", ei, ei, [rim_src("JP")], phrase=r)))
        if self.pack == "BOX":
            w, r, wsrc = self._warn_rbp("ja")
            self.blocks["warning"] = {"kind": "text", "lines": [w], "element_ids": [
                self.el("warning_rbp.ja", "warning_rbp", w, w, wsrc, phrase=r)]}
        self._extra_warning_block("ja")
        self.blocks["jp_statements"] = {"kind": "text", "lines": [p[0] for p in parts],
                                        "element_ids": [p[1] for p in parts] + ["jp_single_use_statement"]}

    def _warn_rbp(self, lang: str) -> tuple[str, dict, list[str]]:
        """RBP warning (risk control RC-003); a {rbp} placeholder is filled from the PLM record."""
        rbp = self.md.plm["technical"]["rated_burst_pressure_atm"]
        text, ref = self.phrase("PH-WARN-RBP", lang, rbp=rbp)
        srcs = ["QMS:qms_risk_controls.yaml#RC-003/control"]
        if "{rbp}" in self.md.phrases["PH-WARN-RBP"]["text"].get(lang, ""):
            srcs.append(src_id("PLM", "plm_spec.json", self.md.plm["record_id"], "technical.rated_burst_pressure_atm"))
        return text, ref, srcs

    def _extra_warning_block(self, lang: str) -> None:
        """Authored warnings (preview): appended to the warning slot of BOX templates only."""
        if not self.extra_warnings:
            return
        if self.pack != "BOX":
            raise CompileError(f"{self.vid}: authored-warning preview needs a BOX label (warning slot)")
        blk = self.blocks.setdefault("warning", {"kind": "text", "lines": [], "element_ids": []})
        for pid in self.extra_warnings:
            w, wref = self.phrase(pid, lang)
            blk["lines"].append(w)
            blk["element_ids"].append(self.el(f"{pid}.{lang}", "authored_warning", w, w,
                                              [f"PHR:phrase_drafts.yaml#{pid}/{lang}"], phrase=wref,
                                              approval=wref["status"]))

    def _udi(self) -> None:
        rec, pack = self.rec, self.pack
        gtin = rec.gtin[pack]
        els = udi.build_elements(gtin, lot=rec.lot, expiry=rec.expiry_date,
                                 prod_date=rec.mfg_date if pack in ("BOX", "SHIPPER") else None)
        hri = udi.to_hri(els)
        srcs = [self.erp(self.md.pack_levels[pack]["gtin_field"]), self.erp("lot"), self.erp("mfg_date"),
                self.erp("shelf_life_months")]
        sym = self.symbol("udi_symbol")
        ids = [self.el("udi_carrier", "udi_carrier", {"elements": [list(e) for e in els], "hri": hri,
                                                     "symbology": self.md.pack_levels[pack]["barcode"]},
                       hri, srcs), self.el("udi_symbol", "udi_symbol", sym["title"], sym["glyph"],
                                           [src_id("CFG", "symbol_packs.yaml", self.symbol_pack, "5.7.10")], symbol=sym)]
        if self.md.pack_levels[pack]["barcode"] == "GS1_128":
            self.blocks["udi_carrier"] = {"kind": "gs1_128", "gs1": [list(e) for e in els], "hri": hri,
                                          "udi_glyph": sym["glyph"], "element_ids": ids}
        else:
            self.blocks["udi_carrier"] = {"kind": "datamatrix", "gs1": [list(e) for e in els],
                                          "hri_lines": [f"({a}){v}" for a, v in els], "udi_glyph": sym["glyph"],
                                          "element_ids": ids}

    def _finish(self) -> dict:
        missing = [e for e in self.req.elements if e not in {v["type"] for v in self.elements.values()}
                   and e not in VIRTUAL_ELEMENTS]
        if missing:
            raise CompileError(f"{self.vid}: no content for required elements {missing}")
        return {
            "spec_version": "1.0", "variant_id": self.vid, "label_version": self.version,
            "label_part_no": self.info["label_part_no"], "sku": self.sku, "market": self.market,
            "pack_level": self.pack, "languages": self.info["languages"], "symbol_pack": self.symbol_pack,
            "rule_packs": {p.pack_id: p.version for p in self.eng.packs_for_market(self.market)},
            "rule_pack_sha256": {p.pack_id: p.sha256 for p in self.eng.packs_for_market(self.market)},
            "batch": {"lot": self.rec.lot, "mfg_date": self.rec.mfg_date.isoformat(),
                      "expiry_date": self.rec.expiry_date.isoformat(), "record": self.rec.src("lot"),
                      "shelf_life_months": self.rec.shelf_life_months, "shelf_life_basis": self.rec.shelf_life_basis},
            "master_data": {"erp_record": self.rec.src("*"), "plm": self.md.plm["record_id"],
                            "rim": self.md.rim["record_id"], "phrase_library": self.md.phrase_meta["version"],
                            "termbase": self.md.termbase_meta["version"]},
            "not_applicable": [{"clause": c.id, "ref": c.ref, "justification": j} for c, j in self.req.not_applicable],
            "elements": self.elements, "blocks": self.blocks}


def _plm_field(etype: str) -> str:
    return {"sterile_state": "sterilization_method", "sterile_barrier": "packaging.UNIT.description",
            "do_not_resterilize": "sterile", "single_use": "single_use",
            "package_damaged": "sterile", "keep_dry": "storage.keep_dry",
            "keep_away_from_sunlight": "storage.keep_away_from_sunlight", "ifu_reference": "prescription_device",
            "caution": "prescription_device", "md_symbol": "product_family_id"}[etype]


def build_spec(vid: str, version: str = "v1", symbol_pack: str | None = None, md: MasterData | None = None,
               engine: RuleEngine | None = None, lot: str | None = None,
               extra_warnings: list[str] | None = None) -> dict:
    """Build the deterministic LabelSpec for one variant (and one ERP batch; default = current lot)."""
    md = md or masterdata.load()
    engine = engine or RuleEngine(md)
    return _SpecBuilder(md, engine, vid, version, symbol_pack, lot, extra_warnings).build()


STATIC_EXCLUDE = {"lot", "use_by_date", "manufacture_date", "udi_carrier", "label_control"}


def static_content_hash(spec: dict) -> str:
    """Hash of the *artwork* content: every block except per-batch variable data (lot, dates, UDI)
    and the revision line. Equal hashes = no template/artwork change."""
    return C.sha256_obj({k: {kk: vv for kk, vv in b.items() if kk != "element_ids"}
                         for k, b in spec["blocks"].items() if k not in STATIC_EXCLUDE})


def layout_spec(spec: dict) -> L.LayoutResult:
    tid, tpl = L.load_template(spec["pack_level"], spec["market"])
    return L.solve(spec["blocks"], tpl, tid)


def render_spec(spec: dict) -> tuple[bytes, bytes, L.LayoutResult]:
    """LabelSpec -> (pdf bytes, png bytes, layout)."""
    lay = layout_spec(spec)
    pdf = render.render_pdf(lay, title=f"{spec['variant_id']} {spec['label_version']}",
                            subject=f"{spec['label_part_no']} - synthetic demo label")
    return pdf, render.rasterise(pdf), lay


def _slot_bboxes(spec: dict, lay: L.LayoutResult) -> dict[str, list[float]]:
    boxes: dict[str, list[float]] = {}
    for it in lay.items:
        b = boxes.setdefault(it.slot, [1e9, 1e9, -1e9, -1e9])
        b[0], b[1] = min(b[0], it.rect[0]), min(b[1], it.rect[1])
        b[2], b[3] = max(b[2], it.rect[2]), max(b[3], it.rect[3])
    return {k: [round(v / C.MM, 2) for v in b] for k, b in boxes.items() if k in spec["blocks"]}


def build_bom(spec: dict, lay: L.LayoutResult, artifacts: dict) -> dict:
    """Label-BOM for one label version (every element with provenance + content hash)."""
    slot_of = {eid: slot for slot, b in spec["blocks"].items() for eid in b.get("element_ids", [])}
    boxes = _slot_bboxes(spec, lay)
    rows = []
    for eid, el in spec["elements"].items():
        core = {k: el[k] for k in ("element_id", "type", "value", "rendered", "sources", "clauses", "symbol",
                                   "phrase", "risk_controls")}
        rows.append({**core, "printed_in_slot": slot_of.get(eid), "slot_bbox_mm": boxes.get(slot_of.get(eid)),
                     "approval_status": el["approval_status"], "content_hash": C.sha256_obj(core)})
    printed = [r for r in rows if r["printed_in_slot"]]
    traced = [r for r in printed if r["sources"] and r["clauses"]]
    return {
        "variant_id": spec["variant_id"], "label_version": spec["label_version"],
        "label_part_no": spec["label_part_no"], "sku": spec["sku"], "market": spec["market"],
        "pack_level": spec["pack_level"], "template": lay.template_id, "symbol_pack": spec["symbol_pack"],
        "rule_packs": spec["rule_packs"], "rule_pack_sha256": spec.get("rule_pack_sha256", {}),
        "master_data": spec["master_data"],
        "spec_sha256": C.sha256_obj(spec),
        "layout": {"scale": lay.scale, "min_font_pt": lay.min_font_pt, "bands": lay.bands},
        "artifacts": artifacts,
        "trace_coverage": {"printed_elements": len(printed), "traced_to_source_and_requirement": len(traced)},
        "label_approval": {"status": "pending RA/QA e-signature",
                           "note": "label-level approvals are recorded in the hash-chained ledger"},
        "not_applicable_clauses": spec["not_applicable"],
        "elements": rows,
    }

