"""Device characteristics and quantities printed on a label, read from the label text (blind verifier).

Every occurrence counts - not just the first: a wrong value anywhere on the label (a second statement, a
warning that repeats the RBP, a JP line) is a finding. Values are compared numerically with PLM / ERP master
data, so ``0.36`` and ``0,36`` are the same number; the unit decides what a number is:

* ``Ø d mm × l mm`` (EN/EU) or ``バルーン径 d mm`` / ``バルーン長 l mm`` (JP) - balloon diameter and length (ERP)
* ``n cm`` - usable length (PLM ``usable_length_cm``; no other length in cm is printed on these labels)
* ``a in (b mm)`` - maximum guidewire diameter in inch and mm (PLM ``guidewire_max_in`` / ``guidewire_max_mm``)
* ``n atm`` - a pressure; attributed to ``NP`` or ``RBP`` by the nearest abbreviation in front of it
* ``QTY n (b × p)`` / ``入数 n本（p本×b箱）`` - quantity and the shipper breakdown (ERP units per box, boxes)
"""
from __future__ import annotations

import re

N = r"(\d+(?:[.,]\d+)?)"
RX = {
    "size": re.compile(r"Ø\s*" + N + r"\s*mm\s*[×xX]\s*" + N + r"\s*mm"),
    "jp_diameter": re.compile(r"バルーン径\s*" + N + r"\s*mm"),
    "jp_length": re.compile(r"バルーン長\s*" + N + r"\s*mm"),
    "usable_length": re.compile(r"(?<![\d.,])" + N + r"\s*cm(?![A-Za-z])"),      # CJK may follow directly
    "guidewire": re.compile(r"(?<![\d.,])" + N + r"\s*in\s*[(（]\s*" + N + r"\s*mm\s*[)）]"),
    "pressure": re.compile(r"(?<![\d.,])" + N + r"\s*atm(?![A-Za-z])"),
    "qty": re.compile(r"\bQTY\s*" + N),
    "qty_ja": re.compile(r"入数\s*" + N + r"\s*本"),
    "breakdown": re.compile(r"\bQTY\s*(\d+)\s*[(（]\s*(\d+)\s*[×xX]\s*(\d+)\s*[)）]"),
    "breakdown_ja": re.compile(r"入数\s*(\d+)\s*本\s*[(（]\s*(\d+)\s*本\s*[×xX]\s*(\d+)\s*箱\s*[)）]"),
}
PRESSURE_OWNER = re.compile(r"(?<![A-Za-z])(RBP|NP)(?![A-Za-z])")


def num(s: str) -> float:
    return float(s.replace(",", "."))


def same(a, b) -> bool:
    try:
        return abs(num(str(a)) - num(str(b))) < 1e-9
    except ValueError:
        return False


def _fmt(v) -> str:
    v = num(str(v))
    return f"{v:g}"


def characteristics(lines, expected: dict, jp: bool) -> dict:
    """Parse every device characteristic on the label and compare it with ``expected`` (diameter_mm,
    length_mm, usable_length_cm, gw_in, gw_mm, np_atm, rbp_atm). Returns {ok, problems, found, boxes}."""
    found: dict[str, list[str]] = {k: [] for k in expected}
    problems, boxes, bad_boxes, unattributed = [], [], [], []

    def add(key, value, ln):
        found[key].append(value)
        boxes.append(ln.bbox)
        if not same(value, expected[key]):
            bad_boxes.append(ln.bbox)
            problems.append(f"{LABELS[key]} {_fmt(value)} {UNITS[key]} (expected {_fmt(expected[key])} {UNITS[key]})")

    for ln in lines:
        t = ln.text
        if jp:
            for m in RX["jp_diameter"].finditer(t):
                add("diameter_mm", m.group(1), ln)
            for m in RX["jp_length"].finditer(t):
                add("length_mm", m.group(1), ln)
        for m in RX["size"].finditer(t):
            add("diameter_mm", m.group(1), ln)
            add("length_mm", m.group(2), ln)
        for m in RX["usable_length"].finditer(t):
            add("usable_length_cm", m.group(1), ln)
        for m in RX["guidewire"].finditer(t):
            add("gw_in", m.group(1), ln)
            add("gw_mm", m.group(2), ln)
        for m in RX["pressure"].finditer(t):
            owners = [o for o in PRESSURE_OWNER.finditer(t[max(0, m.start() - 28):m.start()])]
            if not owners:
                unattributed.append(f"'{m.group(0)}' (no NP / RBP in front of it)")
                bad_boxes.append(ln.bbox)
                continue
            add("rbp_atm" if owners[-1].group(1) == "RBP" else "np_atm", m.group(1), ln)
    missing = [LABELS[k] for k, v in found.items() if not v]
    problems += [f"pressure value {u}" for u in unattributed]
    return {"ok": not problems and not missing, "problems": problems, "missing": missing,
            "found": {k: sorted({_fmt(x) for x in v}) for k, v in found.items()}, "boxes": boxes,
            "bad_boxes": bad_boxes}


LABELS = {"diameter_mm": "balloon diameter", "length_mm": "balloon length", "usable_length_cm": "usable length",
          "gw_in": "guidewire (inch)", "gw_mm": "guidewire (mm)", "np_atm": "NP", "rbp_atm": "RBP"}
UNITS = {"diameter_mm": "mm", "length_mm": "mm", "usable_length_cm": "cm", "gw_in": "in", "gw_mm": "mm",
         "np_atm": "atm", "rbp_atm": "atm"}


def quantities(lines, q: dict, jp: bool) -> dict:
    """Every quantity statement and (shipper) breakdown against ERP: ``q`` = {qty[, boxes, per_box]}."""
    stated, problems, boxes, breakdowns = [], [], [], []
    rx = RX["qty_ja"] if jp else RX["qty"]
    for ln in lines:
        for m in rx.finditer(ln.text):
            stated.append(int(num(m.group(1))))
            boxes.append(ln.bbox)
            if num(m.group(1)) != q["qty"]:
                problems.append(f"quantity {m.group(1)} differs from ERP {q['qty']}")
        for m in RX["breakdown_ja" if jp else "breakdown"].finditer(ln.text):
            qty, a, b = (int(x) for x in m.groups())
            per_box, n_boxes = (a, b) if jp else (b, a)
            breakdowns.append((qty, n_boxes, per_box))
            if n_boxes * per_box != qty:
                problems.append(f"breakdown {n_boxes} × {per_box} = {n_boxes * per_box} contradicts the quantity {qty}")
            if "boxes" in q and (n_boxes, per_box) != (q["boxes"], q["per_box"]):
                problems.append(f"breakdown {n_boxes} boxes × {per_box} units differs from ERP "
                                f"({q['boxes']} boxes × {q['per_box']} units per box)")
    if "boxes" in q and not breakdowns and stated:
        problems.append(f"shipper breakdown (boxes × units per box) not stated - ERP {q['boxes']} × {q['per_box']}")
    return {"ok": bool(stated) and not problems, "stated": stated, "breakdowns": breakdowns, "problems": problems,
            "boxes": boxes}
