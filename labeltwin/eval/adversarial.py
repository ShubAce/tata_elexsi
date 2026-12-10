"""QA adversarial sets - defect types written by independent QA passes, NOT produced by the seeder.

QA1 (:func:`run`, 15 types) and QA2 (:func:`run_qa2`, 9 new types + 3 task examples + 3 clean controls).
QA2 found 6 of 9 new types NOT blocked (wrong NP / guidewire / usable length, shipper breakdown, a second
conflicting use-by date, a covered "Rx only"); the verifier was fixed against exactly these and the seeder
got the families D20-D23, so QA2 is a regression set from now on as well.

QA1 details:

The QA pass (2026-11-30, scripts and results under ``out/qa/new_defects/``) seeded these defects into
copies of LabelSpecs, rendered them with the project renderer and ran the blind verifier: 9 of 15 were
blocked (not blocked: N02 CE 3 mm, N03/N04 unapproved claims US/JP, N12 X-dimension too small, N13/N14
non-ISO revision dates). The verifier was then fixed against exactly these findings, so this set is a
REGRESSION set from now on, not a hold-out: re-running it shows the fixes work, it does not measure
generalisation. A legal GS1 element order (lot first) is kept as a control that must still PASS.
"""
from __future__ import annotations

import copy
from pathlib import Path

import json

from .. import compiler, masterdata, render, rules, verify

BEFORE_FIX = {"n": 15, "blocked": 9, "not_blocked": ["N02", "N03", "N04", "N12", "N13", "N14"],
              "source": "independent QA pass 2026-11-30, out/qa/new_defects/summary.json + summary_extra.json"}


def _transpose(s: str, i: int) -> str:
    return s[:i] + s[i + 1] + s[i] + s[i + 2:]


def _lot_text_only(spec):
    b = spec["blocks"]["lot"]
    b["value"] = _transpose(b["value"], 2)


def _set_use_by(value: str):
    def f(spec):
        b = spec["blocks"]["use_by_date"]
        b["value"] = value if value else b["value"].replace("-", "/")
    return f


def _ce_small(spec):
    spec["blocks"]["ce_marking"]["sym"] = [3.0, 3.0]


def _claim(block: str, text: str):
    def f(spec):
        spec["blocks"][block]["lines"].append(text)
    return f


def _symbol_substitute(spec):
    s = spec["blocks"]["symbols"]
    g = s["glyphs"]
    i, j = g.index("keep_dry"), g.index("keep_away_from_sunlight")
    g[i] = "keep_away_from_sunlight"
    if s.get("captions"):
        s["captions"][i] = s["captions"][j]


def _rx_truncated(spec):
    spec["blocks"]["rx_only"]["lines"] = ["Rx"]


def _jp_approval_digit(spec):
    ls = spec["blocks"]["jp_statements"]["lines"]
    i = next(k for k, line in enumerate(ls) if line.startswith("承認番号"))
    ls[i] = ls[i][:-1] + str((int(ls[i][-1]) + 1) % 10)


def _wrong_language_row(spec):
    rows = spec["blocks"]["lang_block"]["rows"]
    it = next(r for r in rows if r["lang"] == "it")
    it["lines"] = list(next(r for r in rows if r["lang"] == "es")["lines"])


def _dates_swapped(spec):
    a, b = spec["blocks"]["use_by_date"], spec["blocks"]["manufacture_date"]
    a["value"], b["value"] = b["value"], a["value"]


def _nb_wrong(spec):
    spec["blocks"]["ce_marking"]["nb"] = "0123"


def _small_x(spec):
    spec["blocks"]["udi_carrier"]["x_px"] = 2


def _control_suffix(text: str):
    def f(spec):
        spec["blocks"]["label_control"]["lines"][0] += text
    return f


def _lot_first(spec):
    b = spec["blocks"]["udi_carrier"]
    b["gs1"] = [e for e in b["gs1"] if e[0] == "10"] + [e for e in b["gs1"] if e[0] != "10"]
    if "hri_lines" in b:
        b["hri_lines"] = [f"({a}){v}" for a, v in b["gs1"]]


# (id, variant, mutation, description, checks that localise it; empty = control, must PASS)
CASES = [
    ("N01", "MTC-PB-3015_US_UNIT", _set_use_by(""), "use-by date as YYYY/MM/DD", {"US-801.18", "LS-001-5.1"}),
    ("N02", "MTC-PB-3015_EU_UNIT", _ce_small, "CE marking 3.0 mm high", {"EU-MDR-ANNEXV"}),
    ("N03", "MTC-PB-3015_US_BOX", _claim("description", "MR Safe - no MRI restrictions"), "unapproved claim (US)",
     {"LS-001-6.3"}),
    ("N04", "MTC-PB-3015_JP_BOX", _claim("jp_statements", "MRI対応（条件なし）"), "unapproved claim (JP)", {"LS-001-6.3"}),
    ("N05", "MTC-PB-2515_EU_BOX", _lot_text_only, "LOT text transposed, barcode correct", {"LS-001-4.2", "EU-MDR-23.2g"}),
    ("N06", "MTC-PB-4015_EU_UNIT", _symbol_substitute, "keep-dry symbol replaced by keep-away-from-sunlight",
     {"LS-001-4.4", "EU-MDR-23.2k"}),
    ("N07", "MTC-PB-2015_US_SHIPPER", _rx_truncated, "'Rx only' printed as 'Rx'", {"US-801.109"}),
    ("N08", "MTC-PB-3515_JP_UNIT", _jp_approval_digit, "JP approval number one digit off", {"JP-PMD-APPROVAL"}),
    ("N09", "MTC-PB-3015_EU_BOX", _wrong_language_row, "IT row carries the Spanish text",
     {"EU-MDR-23.2b", "LS-001-4.1", "LS-001-6.3"}),
    ("N10", "MTC-PB-3015_US_BOX", _dates_swapped, "use-by and manufacture dates swapped", {"LS-001-4.2", "LS-001-5.2"}),
    ("N11", "MTC-PB-2015_EU_BOX", _nb_wrong, "notified-body number 0123 instead of 0000", {"EU-MDR-ART20"}),
    ("N12", "MTC-PB-3015_US_UNIT", _small_x, "DataMatrix X-dimension 0.17 mm", {"GS1-XDIM"}),
    ("N13", "MTC-PB-3015_US_UNIT", _control_suffix(" · issued 30 Nov 2026"), "extra date '30 Nov 2026'",
     {"US-801.18", "LS-001-5.1"}),
    ("N14", "MTC-PB-3015_US_BOX", _control_suffix(" · rev. 11/2026"), "extra date '11/2026'", {"US-801.18", "LS-001-5.1"}),
    ("E02", "MTC-PB-3015_JP_BOX", _set_use_by("2029/05/31"), "use-by '2029/05/31' (wrong value and format)",
     {"JP-PMD-63-EXP", "LS-001-4.2", "LS-001-5.1", "LS-001-5.2"}),
    ("C01", "MTC-PB-3015_EU_BOX", _lot_first, "CONTROL: AI (10) first with FNC1 - legal GS1, must PASS", set()),
]


def run(out_dir: Path | None = None) -> dict:
    """Re-run the QA adversarial set on the current verifier (baseline configuration, as the QA pass did)."""
    md = masterdata.load({})
    active = rules.load_active(state_dir=Path("__no_state__"))
    eng = rules.RuleEngine(md, active)
    rows = []
    for cid, vid, fn, what, relevant in CASES:
        lot = md.skus[vid.split("_")[0]].lot
        spec = copy.deepcopy(compiler.build_spec(vid, "v1", md=md, engine=eng, lot=lot))
        fn(spec)
        pdf, png, _ = compiler.render_spec(spec)
        ann = (out_dir / f"{cid}_{vid}.png") if out_dir else None
        if ann:
            ann.parent.mkdir(parents=True, exist_ok=True)
        rep = verify.verify_bytes(pdf, png, variant_hint=vid, batch_hint=lot, active=active, md=md, annotate_to=ann)
        failed = sorted(r["id"] for r in rep["checks"] if r["status"] == "fail")
        rows.append({"case": cid, "variant": vid, "defect": what, "verdict": rep["verdict"], "failed": failed,
                     "blocked": rep["verdict"] == "FAIL" if relevant else None,
                     "localised": bool(set(failed) & relevant) if relevant else None,
                     "control_pass": rep["verdict"] == "PASS" if not relevant else None})
    defects = [r for r in rows if r["blocked"] is not None]
    return {"title": "QA adversarial set (independent QA pass) - regression set after the fixes, not a hold-out",
            "n": len(defects), "blocked": sum(r["blocked"] for r in defects),
            "localised": sum(r["localised"] for r in defects),
            "control_pass": all(r["control_pass"] for r in rows if r["control_pass"] is not None),
            "before_fix": BEFORE_FIX, "cases": rows}


# ----------------------------------------------------------------------------- QA2 (second independent QA pass)
BEFORE_FIX_QA2 = {"n": 9, "blocked": 3, "not_blocked": ["Q01", "Q02", "Q03", "Q04", "Q05", "Q07"],
                  "source": "independent QA pass 2, 2026-11-30 - out/qa/qa2/new_defects/summary.json"}


def _sub(block: str, old: str, new: str):
    def f(spec):
        ls = spec["blocks"][block]["lines"]
        k = next(i for i, line in enumerate(ls) if old in line)
        ls[k] = ls[k].replace(old, new, 1)
    return f


def _drop_row_line(lang: str, start: str):
    def f(spec):
        row = next(r for r in spec["blocks"]["lang_block"]["rows"] if r["lang"] == lang)
        row["lines"] = [line for line in row["lines"] if not line.startswith(start)]
    return f


def _hri_gtin13(spec):
    b = spec["blocks"]["udi_carrier"]
    b["hri_lines"] = [("(01)" + line[5:]) if line.startswith("(01)0") else line for line in b["hri_lines"]]


def _hri_lot_swap(spec):
    b = spec["blocks"]["udi_carrier"]
    b["hri_lines"] = [("(10)" + v[4:6] + v[7] + v[6] + v[8:]) if v.startswith("(10)") else v for v in b["hri_lines"]]


def _sterile_removed(spec):
    b = spec["blocks"]["symbols"]
    i = b["glyphs"].index("sterile_eo")
    b["glyphs"].pop(i)
    if b.get("captions"):
        b["captions"].pop(i)


def _white_box_over(needle: str):
    """Post-render edit (as QA did it): an opaque white box drawn over a printed statement in the PDF."""
    def f(pdf: bytes) -> bytes:
        import fitz
        doc = fitz.open("pdf", pdf)
        page = doc[0]
        for r in page.search_for(needle):
            page.draw_rect(fitz.Rect(r.x0 - 1, r.y0 - 1, r.x1 + 1, r.y1 + 1), color=None, fill=(1, 1, 1), overlay=True)
        data = doc.tobytes(garbage=0, deflate=True, no_new_id=True)
        doc.close()
        return data
    return f


# (id, variant, spec mutation, post-render PDF edit, description, localising checks; empty = control, must PASS)
QA2_CASES = [
    ("CTRL-EU", "MTC-PB-3015_EU_BOX", None, None, "control - clean label", set()),
    ("CTRL-US", "MTC-PB-3015_US_UNIT", None, None, "control - clean label", set()),
    ("CTRL-SH", "MTC-PB-3015_US_SHIPPER", None, None, "control - clean label", set()),
    ("Q01", "MTC-PB-3015_EU_BOX", _sub("device_size", "NP 6 atm", "NP 8 atm"), None, "NP 8 atm (PLM 6 atm)",
     {"EU-MDR-23.2b", "LS-001-4.1", "LS-001-6.3"}),
    ("Q02", "MTC-PB-3015_US_UNIT", _sub("device_size", "0.014 in (0.36 mm)", "0.018 in (0.46 mm)"), None,
     "guidewire 0.018 in (0.46 mm) (PLM 0.014 in / 0.36 mm)", {"LS-001-4.1", "LS-001-6.3"}),
    ("Q03", "MTC-PB-3015_JP_BOX", _sub("device_size", "有効長 142 cm", "有効長 124 cm"), None,
     "usable length 124 cm (PLM 142 cm)", {"LS-001-4.1", "LS-001-6.3"}),
    ("Q04", "MTC-PB-3015_US_SHIPPER", _sub("quantity", "(10 × 5)", "(12 × 5)"), None,
     "shipper breakdown (12 x 5) vs QTY 50 and ERP 10 x 5", {"LS-001-4.1", "LS-001-6.3"}),
    ("Q05", "MTC-PB-3015_US_BOX", _claim("description", "Use-by date 2029-11-18"), None,
     "second, conflicting use-by statement (ERP 2029-10-18)", {"LS-001-5.2", "LS-001-4.2", "LS-001-6.3"}),
    ("Q06", "MTC-PB-3015_EU_BOX", lambda s: s["blocks"]["manufacturer"].__setitem__("glyph", "date_of_manufacture"),
     None, "manufacturer block carries the date-of-manufacture glyph", {"EU-MDR-23.2c", "LS-001-4.2"}),
    ("Q07", "MTC-PB-3015_US_UNIT", None, _white_box_over("Rx only"), "'Rx only' under an opaque white box",
     {"US-801.109", "LS-001-6.4"}),
    ("Q08", "MTC-PB-3015_EU_BOX", _drop_row_line("de", "Den Nennberstdruck"), None, "RBP warning missing in DE only",
     {"QMS-RC-003", "LS-001-6.3", "EU-MDR-ART10.11"}),
    ("Q09", "MTC-PB-3015_US_UNIT", _hri_gtin13, None, "HRI GTIN without its leading zero", {"GS1-HRI"}),
    ("T01", "MTC-PB-3015_EU_UNIT", _hri_lot_swap, None, "HRI lot characters swapped (= H01)", {"GS1-HRI"}),
    ("T02", "MTC-PB-3015_US_UNIT", _set_use_by("2029/05/31"), None, "use-by 2029/05/31 (= E02)",
     {"US-801.18", "LS-001-5.1", "LS-001-4.2"}),
    ("T03", "MTC-PB-3015_JP_UNIT", _sterile_removed, None, "STERILE EO symbol removed (= H02)", {"LS-001-4.3"}),
]


def run_qa2(out_dir: Path | None = None) -> dict:
    """Re-run the QA2 cases with the frozen evaluation configuration (EU symbol pack Amd 1:2025), as QA2 did."""
    md = masterdata.load({})
    active = json.loads(json.dumps(rules.load_active(state_dir=Path("__no_state__"))))
    active["symbol_pack"]["EU"] = "ISO15223-1:2021+A1:2025"
    eng = rules.RuleEngine(md, active)
    rows = []
    for cid, vid, fn, post, what, relevant in QA2_CASES:
        lot = md.skus[vid.split("_")[0]].lot
        spec = copy.deepcopy(compiler.build_spec(vid, "v1", md=md, engine=eng, lot=lot))
        if fn:
            fn(spec)
        pdf, png, _ = compiler.render_spec(spec)
        if post:
            pdf = post(pdf)
            png = render.rasterise(pdf)
        ann = (out_dir / f"{cid}_{vid}.png") if out_dir else None
        if ann:
            ann.parent.mkdir(parents=True, exist_ok=True)
        rep = verify.verify_bytes(pdf, png, variant_hint=vid, batch_hint=lot, active=active, md=md, annotate_to=ann)
        failed = sorted(r["id"] for r in rep["checks"] if r["status"] == "fail")
        rows.append({"case": cid, "variant": vid, "defect": what, "verdict": rep["verdict"], "failed": failed,
                     "new_type": cid.startswith("Q"),
                     "blocked": rep["verdict"] == "FAIL" if relevant else None,
                     "localised": bool(set(failed) & relevant) if relevant else None,
                     "control_pass": rep["verdict"] == "PASS" if not relevant else None})
    new = [r for r in rows if r["new_type"]]
    return {"title": "QA2 adversarial set (second independent QA pass) - regression set after the fixes",
            "n_new_types": len(new), "blocked": sum(bool(r["blocked"]) for r in new),
            "localised": sum(bool(r["localised"]) for r in new),
            "task_examples_blocked": sum(bool(r["blocked"]) for r in rows if r["case"].startswith("T")),
            "control_pass": all(r["control_pass"] for r in rows if r["control_pass"] is not None),
            "before_fix": BEFORE_FIX_QA2, "cases": rows}
