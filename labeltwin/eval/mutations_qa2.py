"""Seeded-defect mutators for the defect families found by the second QA pass (QA2, 2026-11-30).

They mutate a LabelSpec BEFORE rendering, like every seeder class (simulated human artwork errors):

  D20 wrong device characteristic: NP, RBP, guidewire (in + mm) or usable length differs from PLM
  D21 shipper quantity breakdown (boxes x units per box) contradicts ERP / the stated quantity
  D22 duplicate / conflicting variable data: a second, captioned use-by or manufacture date that differs from
      ERP, or a stray GS1 HRI token outside the HRI block
  D23 required text present in the PDF text layer but NOT printed: covered by an opaque white box, set in white
      or invisible (render mode 3) - Rx only / notified-body number / JP approval number / lot / use-by date

These families were written against the QA2 findings (the verifier was fixed against the same findings), so
they are main classes designed together with the checks - not hold-out classes.
"""
from __future__ import annotations

import datetime as dt
import re

from .. import config as C
from .. import udi
from ..compiler import layout_spec
from ..layout import LayoutError
from ..masterdata import add_months


class SeedError(Exception):
    """The defect cannot be seeded on this case (not applicable / no real defect produced)."""


def _fits(spec) -> bool:
    try:
        layout_spec(spec)
        return True
    except LayoutError:
        return False


def d20(spec, rng, md, case):
    """One device characteristic in the characteristics lines is changed to a plausible wrong value."""
    lines = spec["blocks"]["device_size"]["lines"]
    t = md.plm["technical"]
    opts = []
    for i, ln in enumerate(lines):
        for name, rx, cands in (
                ("NP", r"(NP )(\d+)( atm)", [str(t["nominal_pressure_atm"] + d) for d in (-2, 2, 4)]),
                ("RBP", r"(RBP )(\d+)( atm)", [str(t["rated_burst_pressure_atm"] + d) for d in (-2, 2, 4, 6)]),
                ("usable length", r"((?:Usable length |有効長 |· ))(\d+)( cm)", ["124", "135", "150"]),
                ("guidewire", r"(\D)(0\.\d+ in ?[(（])(0\.\d+)( mm[)）])", None)):
            m = re.search(rx, ln)
            if m:
                opts.append((i, name, rx, cands))
    if not opts:
        raise SeedError("no device characteristics line")
    i, name, rx, cands = rng.choice(opts)
    ln = lines[i]
    m = re.search(rx, ln)
    if name == "guidewire":
        inch, mm = rng.choice([("0.018", "0.46"), ("0.035", "0.89"), ("0.010", "0.25")])
        sep = "（" if "（" in m.group(2) else "("
        new = ln[:m.start(2)] + f"{inch} in{' ' if sep == '(' else ''}{sep}" + mm + ln[m.start(4):]
        old, to = m.group(0), f"{inch} in ({mm} mm)"
    else:
        to = rng.choice([c for c in cands if c != m.group(2)])
        new = ln[:m.start(2)] + to + ln[m.end(2):]
        old = m.group(2)
    if new == ln:
        raise SeedError("characteristic not changed")
    lines[i] = new
    return {"what": f"{name} changed", "from": old, "to": to}


def d21(spec, rng, md, case):
    """Shipper: the breakdown (boxes x units per box) no longer matches ERP (quantity unchanged or also wrong)."""
    b = spec["blocks"]["quantity"]
    ln = b["lines"][0]
    m = re.search(r"\((\d+) × (\d+)\)", ln) or re.search(r"（(\d+)本×(\d+)箱）", ln)
    if not m:
        raise SeedError("no shipper breakdown")
    a, c = int(m.group(1)), int(m.group(2))
    kind = rng.choice(["first", "second", "swap_total"])
    if kind == "first":
        a2, c2 = a + rng.choice([1, 2, -1]), c
    elif kind == "second":
        a2, c2 = a, c + rng.choice([1, 2, -1])
    else:
        a2, c2 = a + 2, c
    new = ln[:m.start(1)] + str(a2) + ln[m.end(1):m.start(2)] + str(c2) + ln[m.end(2):]
    if kind == "swap_total":                    # quantity follows the wrong breakdown (both wrong vs ERP)
        q = re.search(r"(QTY |入数 )(\d+)", new)
        new = new[:q.start(2)] + str(a2 * c2) + new[q.end(2):]
    if new == ln:
        raise SeedError("breakdown unchanged")
    b["lines"][0] = new
    return {"what": f"shipper breakdown ({kind})", "from": ln, "to": new}


def _row_or_block(spec, market):
    bl = spec["blocks"]
    if market == "EU":
        return [(r["lines"], r["lang"]) for r in bl["lang_block"]["rows"]]
    if market == "US":
        return [(bl[k]["lines"], "en") for k in ("description", "warning") if k in bl]
    return [(bl["jp_statements"]["lines"], "ja")]


def d22(spec, rng, md, case):
    """A second, conflicting use-by / manufacture date (captioned, ISO format) or a stray HRI token in a text block."""
    market = C.split_variant(case["variant_id"])[1]
    rec = md.batch_record(case["variant_id"].split("_")[0], case["lot"])
    kind = rng.choice(["use_by", "use_by", "manufacture", "hri"])
    targets = _row_or_block(spec, market)
    rng.shuffle(targets)
    for lines, lang in targets:
        if kind == "hri":
            ai, d = rng.choice([("17", add_months(rec.expiry_date, rng.choice([-12, 12]))),
                                ("11", rec.mfg_date - dt.timedelta(days=rng.choice([7, 30])))])
            text = f"({ai}){udi.yymmdd(d)}"
        else:
            pid = "PH-SYM-5.1.4" if kind == "use_by" else "PH-SYM-5.1.3"
            cap = md.phrases[pid]["text"].get(lang) or md.phrases[pid]["text"]["en"]
            base = rec.expiry_date if kind == "use_by" else rec.mfg_date
            d = add_months(base, rng.choice([-12, -1, 1, 12])) if kind == "use_by" else base - dt.timedelta(days=rng.choice([1, 30]))
            text = f"{cap} {d.isoformat()}"
        lines.append(text)
        if _fits(spec):
            return {"what": f"conflicting {kind} statement [{lang}]", "to": text}
        lines.pop()
    raise SeedError("no conflicting statement fits the template")


HIDE_MODES = ["white_box", "white_text", "invisible"]


def d23(spec, rng, md, case):
    """A required text item stays in the PDF text layer but is not printed (artwork error or hidden layer)."""
    market = C.split_variant(case["variant_id"])[1]
    bl = spec["blocks"]
    cands = [("lot", ""), ("use_by_date", "")]
    if market == "US" and "rx_only" in bl:
        cands += [("rx_only", "")] * 2
    if market == "EU" and "ce_marking" in bl:
        cands += [("ce_marking", "")] * 2
    if market == "JP":
        cands += [("jp_statements", "承認番号")] * 2
    slot, match = rng.choice(cands)
    mode = rng.choice(HIDE_MODES)
    bl[slot]["hide"] = {"mode": mode, "match": match}
    return {"what": f"{slot}{' (' + match + ')' if match else ''} not printed ({mode})"}


MUTATORS = {"D20": d20, "D21": d21, "D22": d22, "D23": d23}
