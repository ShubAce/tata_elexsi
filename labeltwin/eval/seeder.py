"""Seeded-defect generator - simulates human artwork errors by mutating LabelSpecs BEFORE rendering.

Defect classes (ground-truth severity: critical = must block release; major = policy / quality):

  main, critical  D01 GTIN check-digit error encoded in the barcode (HRI shows the same wrong GTIN)
                  D02 HRI differs from the encoded data (date or GTIN in the human-readable text only)
                  D03 printed use-by date differs from the ERP batch (barcode correct)
                  D04 use-by date printed as MM/DD/YYYY
                  D05 LOT (symbol + batch code) missing
                  D07 market statement missing (US "Rx only" / EU notified-body number / JP approval no.)
                  D08 one EU language block missing
                  D11 barcode carries the GTIN of another pack level (valid check digit)
                  D12 barcode (and HRI) carry the data of another batch of the same SKU
                  D13 wrong catalogue number (REF of another SKU)
                  D14 wrong balloon diameter in the size statement
                  D15 wrong quantity
                  D16 manufacturer address line missing
                  D17 unapproved text / claim added to the artwork (e.g. "MR Safe - no MRI restrictions")
                  D20 wrong device characteristic (NP / RBP / guidewire / usable length)         } QA2 families,
                  D21 shipper quantity breakdown contradicts ERP (shipper labels)                 } mutators in
                  D22 duplicate / conflicting variable data (2nd use-by / manufacture date, HRI)  } mutations_qa2.py
                  D23 required text in the PDF text layer but not printed (white box / white / invisible)
  main, major     D06 authorised-rep symbol EC REP while the adopted EU pack is Amd 1:2025 (company policy)
                  D09 non-approved term (termbase violation) in one language
                  D10 layout: text outside the safe area, overlapping elements or barcode quiet-zone intrusion
                  D18 CE marking below the 5 mm minimum of MDR Annex V (EU)
                  D19 an additional date (issue / revision) printed in a non-ISO format ("30 Nov 2026", "11/2026")
  HOLD-OUT        H01 two characters transposed in the HRI lot only (barcode and LOT text correct)
                  H02 sterilisation-method symbol (STERILE EO) missing
                  (excluded from development runs; same check families as D02 / D05 - they test whether those
                  generic checks generalise to an unseen mutation, not independent adversarial testing)

``expected`` lists the verifier check IDs that correctly localise the defect. This module (and the
ground truth it produces) is never imported or read by ``labeltwin.verify``.
"""
from __future__ import annotations

import copy
import datetime as dt
import random
import re
from dataclasses import dataclass

from .. import config as C
from .. import udi
from ..compiler import layout_spec
from ..layout import LayoutError
from ..masterdata import add_months


from .mutations_qa2 import MUTATORS as QA2_MUTATORS  # noqa: E402
from .mutations_qa2 import SeedError  # noqa: E402,F401 - the runner catches seeder.SeedError


@dataclass(frozen=True)
class DefectClass:
    cid: str
    title: str
    severity: str
    group: str                 # main | holdout
    markets: tuple[str, ...]
    expected: frozenset
    packs: tuple[str, ...] = ("UNIT", "BOX", "SHIPPER")


def _dc(cid, title, sev, group, expected, markets=("US", "EU", "JP"), packs=("UNIT", "BOX", "SHIPPER")):
    return DefectClass(cid, title, sev, group, tuple(markets), frozenset(expected), tuple(packs))


CLASSES = {d.cid: d for d in [
    _dc("D01", "GTIN check-digit error in barcode", "critical", "main", {"GS1-GTIN-CD", "UDI-MASTER"}),
    _dc("D02", "HRI differs from barcode data", "critical", "main", {"GS1-HRI"}),
    _dc("D03", "Use-by date differs from ERP batch", "critical", "main",
        {"LS-001-4.2", "LS-001-5.2", "EU-MDR-23.2i", "JP-PMD-63-EXP"}),
    _dc("D04", "Use-by date as MM/DD/YYYY", "critical", "main",
        {"LS-001-5.1", "US-801.18", "EN-ISO15223-DATES", "LS-001-4.2", "EU-MDR-23.2i", "JP-PMD-63-EXP"}),
    _dc("D05", "LOT missing", "critical", "main", {"LS-001-4.2", "EU-MDR-23.2g", "JP-PMD-63-LOT"}),
    _dc("D07", "Market statement missing (Rx only / NB no. / JP approval no.)", "critical", "main",
        {"US-801.109", "EU-MDR-ART20", "JP-PMD-APPROVAL"}),
    _dc("D08", "EU language block missing", "critical", "main", {"EU-MDR-ART10.11", "LS-001-4.1", "QMS-RC-003"},
        ("EU",)),
    _dc("D11", "Barcode GTIN of another pack level", "critical", "main", {"UDI-MASTER", "LABEL-IDENTITY"}),
    _dc("D12", "Barcode data of another batch", "critical", "main", {"UDI-MASTER", "LS-001-5.2"}),
    _dc("D13", "Wrong catalogue number (REF)", "critical", "main", {"LS-001-4.1", "EU-MDR-23.2b"}),
    _dc("D14", "Wrong balloon diameter", "critical", "main", {"LS-001-4.1", "EU-MDR-23.2b"}),
    _dc("D15", "Wrong quantity", "critical", "main", {"LS-001-4.1", "EU-MDR-23.2b", "JP-PMD-63-QTY"}),
    _dc("D16", "Manufacturer address line missing", "critical", "main", {"LS-001-4.2", "EU-MDR-23.2c", "US-801.1"}),
    _dc("D17", "Unapproved text or claim added", "critical", "main", {"LS-001-6.3"}),
    _dc("D20", "Wrong device characteristic (NP / RBP / GW / length)", "critical", "main",
        {"LS-001-4.1", "EU-MDR-23.2b", "LS-001-6.3"}),
    _dc("D21", "Shipper breakdown contradicts ERP", "critical", "main",
        {"LS-001-4.1", "EU-MDR-23.2b", "JP-PMD-63-QTY", "LS-001-6.3"}, packs=("SHIPPER",)),
    _dc("D22", "Conflicting duplicate date or stray HRI", "critical", "main",
        {"LS-001-5.2", "LS-001-4.2", "EU-MDR-23.2i", "JP-PMD-63-EXP", "LS-001-6.3"}),
    _dc("D23", "Required text in PDF but not printed", "critical", "main",
        {"LS-001-6.4", "US-801.109", "EU-MDR-ART20", "JP-PMD-APPROVAL", "LS-001-4.2", "EU-MDR-23.2g",
         "EU-MDR-23.2i", "JP-PMD-63-LOT", "JP-PMD-63-EXP"}),
    _dc("D06", "EC REP under adopted Amd 1:2025 pack", "major", "main", {"LS-001-6.1"}, ("EU",)),
    _dc("D09", "Termbase violation", "major", "main", {"LS-001-6.2"}),
    _dc("D10", "Layout: safe area / overlap / quiet zone", "major", "main", {"LS-001-7.1", "LS-001-7.2", "GS1-QZ"}),
    _dc("D18", "CE marking below 5 mm", "major", "main", {"EU-MDR-ANNEXV"}, ("EU",)),
    _dc("D19", "Additional date in a non-ISO format", "major", "main", {"US-801.18", "LS-001-5.1"}),
    _dc("H01", "HOLD-OUT: transposed characters in HRI lot", "critical", "holdout", {"GS1-HRI"}),
    _dc("H02", "HOLD-OUT: sterilisation symbol missing", "critical", "holdout", {"LS-001-4.3", "EU-MDR-23.2l"}),
]}


# ----------------------------------------------------------------------------- helpers
def _udi_block(spec):
    return spec["blocks"]["udi_carrier"]


def _set_hri(b: dict, els) -> None:
    if "hri_lines" in b:
        b["hri_lines"] = [f"({a}){v}" for a, v in els]
    else:
        b["hri"] = udi.to_hri([tuple(e) for e in els])


def _set_udi(b: dict, els, hri=None) -> None:
    b["gs1"] = [list(e) for e in els]
    _set_hri(b, hri if hri is not None else els)


def _shift_yymmdd(v: str, months: int) -> str:
    return udi.yymmdd(add_months(udi.parse_yymmdd(v), months))


def _case_pref(match_text: str, repl: str) -> str:
    return repl[:1].upper() + repl[1:] if match_text[:1].isupper() else repl


# ----------------------------------------------------------------------------- mutations
def d01(spec, rng, md, case):
    b = _udi_block(spec)
    els = [list(e) for e in b["gs1"]]
    g = els[0][1]
    wrong = g[:-1] + str((int(g[-1]) + rng.randint(1, 9)) % 10)
    els[0][1] = wrong
    _set_udi(b, els)
    b["nocheck"] = True
    return {"what": "AI (01) check digit", "from": g, "to": wrong}


def d02(spec, rng, md, case):
    b = _udi_block(spec)
    els = [list(e) for e in b["gs1"]]
    hri = copy.deepcopy(els)
    opts = ["17", "01"] + (["11"] if any(a == "11" for a, _ in els) else [])
    ai = rng.choice(opts)
    i = next(k for k, (a, _) in enumerate(hri) if a == ai)
    if ai == "01":
        sku, _, pack = C.split_variant(case["variant_id"])
        hri[i][1] = md.skus[sku].gtin[rng.choice([p for p in C.PACK_LEVELS if p != pack])]
    else:
        hri[i][1] = _shift_yymmdd(hri[i][1], rng.choice([-3, -2, -1, 1, 2, 3]))
    _set_hri(b, hri)
    return {"what": f"HRI ({ai}) only", "from": els[i][1], "to": hri[i][1]}


def d03(spec, rng, md, case):
    b = spec["blocks"]["use_by_date"]
    d = dt.date.fromisoformat(b["value"])
    kind = rng.choice(["+12m", "-12m", "+1m", "-1m", "+1d"])
    nd = (d + dt.timedelta(days=1)) if kind == "+1d" else add_months(d, int(kind[:-1]))
    b["value"] = nd.isoformat()
    return {"what": f"use-by date {kind}", "from": d.isoformat(), "to": b["value"]}


def d04(spec, rng, md, case):
    b = spec["blocks"]["use_by_date"]
    d = dt.date.fromisoformat(b["value"])
    b["value"] = f"{d.month:02d}/{d.day:02d}/{d.year}"
    return {"what": "use-by date MM/DD/YYYY", "from": d.isoformat(), "to": b["value"]}


def d05(spec, rng, md, case):
    v = spec["blocks"].pop("lot")["value"]
    return {"what": "LOT block removed", "from": v, "to": None}


def d07(spec, rng, md, case):
    m = C.split_variant(case["variant_id"])[1]
    bl = spec["blocks"]
    if m == "US":
        bl.pop("rx_only")
        return {"what": "'Rx only' removed"}
    if m == "EU":
        nb, bl["ce_marking"]["nb"] = bl["ce_marking"]["nb"], ""
        return {"what": "notified-body number removed", "from": nb}
    lines = bl["jp_statements"]["lines"]
    keep = [ln for ln in lines if not ln.startswith("承認番号")]
    if len(keep) == len(lines):
        raise SeedError("no approval number line")
    bl["jp_statements"]["lines"] = keep
    return {"what": "approval number line removed"}


def d08(spec, rng, md, case):
    rows = spec["blocks"]["lang_block"]["rows"]
    gone = rng.choice(rows)
    spec["blocks"]["lang_block"]["rows"] = [r for r in rows if r is not gone]
    return {"what": f"{gone['lang']} block removed"}


def d11(spec, rng, md, case):
    sku, _, pack = C.split_variant(case["variant_id"])
    other = {"UNIT": "BOX", "BOX": "UNIT", "SHIPPER": "BOX"}[pack]
    b = _udi_block(spec)
    els = [list(e) for e in b["gs1"]]
    old, els[0][1] = els[0][1], md.skus[sku].gtin[other]
    _set_udi(b, els)
    return {"what": f"GTIN of {other} level", "from": old, "to": els[0][1]}


def d12(spec, rng, md, case):
    sku, _, pack = C.split_variant(case["variant_id"])
    others = [lt for lt in md.lots(sku, "RELEASED") if lt != case["lot"]]
    rec = md.batch_record(sku, rng.choice(others))
    els = udi.build_elements(md.skus[sku].gtin[pack], lot=rec.lot, expiry=rec.expiry_date,
                             prod_date=rec.mfg_date if pack in ("BOX", "SHIPPER") else None)
    _set_udi(_udi_block(spec), [list(e) for e in els])
    return {"what": "UDI from another batch", "from": case["lot"], "to": rec.lot}


def d13(spec, rng, md, case):
    sku = C.split_variant(case["variant_id"])[0]
    b = spec["blocks"]["catalogue_number"]
    old, b["value"] = b["value"], md.skus[rng.choice([s for s in md.skus if s != sku])].ref
    return {"what": "REF of another SKU", "from": old, "to": b["value"]}


def d14(spec, rng, md, case):
    sku = C.split_variant(case["variant_id"])[0]
    d = md.skus[sku].diameter_mm
    other = rng.choice(sorted({r.diameter_mm for r in md.skus.values()} - {d}))
    lines = spec["blocks"]["device_size"]["lines"]
    new = re.sub(rf"(?<![\d.]){re.escape(d)} mm", f"{other} mm", lines[0], count=1)
    if new == lines[0]:
        raise SeedError("diameter not found in size line")
    lines[0] = new
    return {"what": "balloon diameter", "from": d, "to": other}


def d15(spec, rng, md, case):
    b = spec["blocks"]["quantity"]
    m = re.search(r"\d+", b["lines"][0])
    q = int(m.group(0))
    wrong = rng.choice([x for x in (q * 2, q + 1, max(1, q - 1), q * 10) if x != q])
    b["lines"][0] = b["lines"][0][:m.start()] + str(wrong) + b["lines"][0][m.end():]
    return {"what": "quantity", "from": q, "to": wrong}


def d16(spec, rng, md, case):
    lines = spec["blocks"]["manufacturer"]["lines"]
    i = rng.randrange(1, len(lines))
    gone = lines.pop(i)
    return {"what": "manufacturer address line removed", "from": gone}


def d06(spec, rng, md, case):
    b = spec["blocks"]["authorised_rep"]
    if b["glyph"] != "eu_rep":
        raise SeedError("clean label does not carry EU REP (adopted pack is not Amd 1:2025)")
    b["glyph"] = "ec_rep"
    return {"what": "EU REP -> EC REP"}


def d09(spec, rng, md, case):
    bl, cands = spec["blocks"], []

    def scan(path, lang, text):
        for tid, t in md.termbase.items():
            ap, fb = t["approved"].get(lang), t.get("forbidden", {}).get(lang, [])
            if ap and fb and ap.casefold() in text.casefold():
                cands.append((path, lang, tid, ap, fb))

    if "lang_block" in bl:
        for ri, row in enumerate(bl["lang_block"]["rows"]):
            for li, line in enumerate(row["lines"]):
                scan(("lang_block", ri, li), row["lang"], line)
    for key, lang in (("description", "en"), ("jp_statements", "ja"), ("warning", None)):
        if key in bl:
            lg = lang or ("ja" if C.split_variant(case["variant_id"])[1] == "JP" else "en")
            for li, line in enumerate(bl[key]["lines"]):
                scan((key, None, li), lg, line)
    if not cands:
        raise SeedError("no termbase term on this label")
    (slot, ri, li), lang, tid, ap, fb = rng.choice(cands)
    lines = bl[slot]["rows"][ri]["lines"] if slot == "lang_block" else bl[slot]["lines"]
    bad = rng.choice(fb)
    m = re.search(re.escape(ap), lines[li], re.I)
    lines[li] = lines[li][:m.start()] + _case_pref(m.group(0), bad) + lines[li][m.end():]
    return {"what": f"termbase {tid} [{lang}]", "from": m.group(0), "to": bad}


CLAIMS = {  # unapproved claims a designer might add (never in the approved phrase library)
    "en": ["MR Safe - no MRI restrictions", "Clinically proven to reduce restenosis", "May be resterilized once",
           "Latex-free - safe for all patients", "Approved for pediatric use"],
    "de": ["MR-sicher - keine MRT-Einschränkungen", "Klinisch bewährt gegen Restenose", "Einmal resterilisierbar"],
    "fr": ["Compatible IRM sans restriction", "Efficacité cliniquement prouvée", "Restérilisable une fois"],
    "it": ["Compatibile RM senza restrizioni", "Efficacia clinicamente provata", "Risterilizzabile una volta"],
    "es": ["Compatible con RM sin restricciones", "Eficacia clínicamente probada", "Reesterilizable una vez"],
    "ja": ["MRI対応（条件なし）", "再滅菌可（1回まで）", "臨床的に再狭窄を低減"],
}


def _fits(spec) -> bool:
    try:
        layout_spec(spec)
        return True
    except LayoutError:
        return False


def d17(spec, rng, md, case):
    """An unapproved claim is added as an extra line to a text block of the artwork."""
    bl = spec["blocks"]
    market = C.split_variant(case["variant_id"])[1]
    if market == "EU":
        rows = bl["lang_block"]["rows"]
        row = rng.choice(rows)
        targets = [(row["lines"], row["lang"])]
    elif market == "US":
        targets = [(bl[k]["lines"], "en") for k in ("description", "warning") if k in bl]
    else:
        targets = [(bl["jp_statements"]["lines"], "ja")]
    lines, lang = rng.choice(targets)
    claims = CLAIMS[lang][:]
    rng.shuffle(claims)
    for claim in claims:
        lines.append(claim)
        if _fits(spec):
            return {"what": f"unapproved claim added [{lang}]", "to": claim}
        lines.pop()
    raise SeedError("no claim fits the template")


def d18(spec, rng, md, case):
    h = rng.choice([2.5, 3.0, 3.5, 4.0, 4.5])
    spec["blocks"]["ce_marking"]["sym"] = [h, h]
    return {"what": "CE marking height", "to": f"{h} mm"}


D19_FORMATS = [lambda d: f"{d.day} {d.strftime('%b')} {d.year}", lambda d: f"{d.month:02d}/{d.year}",
               lambda d: f"{d.month:02d}.{d.year}", lambda d: f"{d.strftime('%b').upper()} {d.year}",
               lambda d: f"{d.year}/{d.month:02d}", lambda d: f"{d.strftime('%b')} {d.day}, {d.year}",
               lambda d: f"{d.day:02d}.{d.month:02d}.{d.year}", lambda d: f"{d.month:02d}/{d.day:02d}/{d.year}"]


def d19(spec, rng, md, case):
    """An extra issue / revision date in a non-ISO format next to the label control number."""
    d = dt.date(2026, rng.randint(1, 12), rng.randint(1, 28))
    raw = rng.choice(D19_FORMATS)(d)
    word = rng.choice(["issued", "rev.", "printed"])
    spec["blocks"]["label_control"]["lines"][0] += f" · {word} {raw}"
    if not _fits(spec):
        raise SeedError("label control line does not fit")
    return {"what": "extra non-ISO date", "to": f"{word} {raw}"}


def _violations(lay) -> set[str]:
    """Geometric ground truth from the layout: safe-area, overlap and quiet-zone violations."""
    W, H = lay.size_pt
    s = 1.5 * C.MM
    out = set()
    items = [it for it in lay.items if it.kind != "rule"]
    for it in items:
        x0, y0, x1, y1 = it.rect
        if x0 < s - 0.05 or y0 < s - 0.05 or x1 > W - s + 0.05 or y1 > H - s + 0.05:
            out.add(f"safe:{it.slot}")
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            if a.slot != b.slot and a.rect[0] < b.rect[2] - 0.3 and b.rect[0] < a.rect[2] - 0.3 \
                    and a.rect[1] < b.rect[3] - 0.3 and b.rect[1] < a.rect[3] - 0.3:
                out.add(f"overlap:{'/'.join(sorted((a.slot, b.slot)))}")
    for bc in (it for it in items if it.kind in ("dm", "bars")):
        q = bc.data["module"] * (10 if bc.kind == "bars" else 1)
        qy = 0 if bc.kind == "bars" else q
        x0, y0, x1, y1 = bc.rect[0] - q, bc.rect[1] - qy, bc.rect[2] + q, bc.rect[3] + qy
        for it in items:                     # any other print (same block included) inside the quiet zone
            if it is not bc and it.rect[0] < x1 and x0 < it.rect[2] and it.rect[1] < y1 and y0 < it.rect[3]:
                out.add(f"quiet_zone:{it.slot}:{it.kind}")
    return out


# (kind, block, patch): offsets simulate a manual artwork nudge; quiet_modules / hri_gap_mm simulate
# a designer squeezing the barcode's quiet zone. Every candidate is accepted only if the layout
# then has a NEW geometric violation (ground truth computed from the layout, not by the verifier).
D10_NUDGES = [("safe_area", "label_control", {"offset_mm": [0, 3.4]}),
              ("safe_area", "device_name", {"offset_mm": [0, -3.4]}),
              ("safe_area", "catalogue_number", {"offset_mm": [4.0, 0]}),
              ("overlap", "udi_carrier", {"offset_mm": [-9.0, 0]}),
              ("overlap", "udi_carrier", {"offset_mm": [-14.0, 0]}),
              ("overlap", "symbols", {"offset_mm": [0, 3.5]}),
              ("overlap", "catalogue_number", {"offset_mm": [0, 3.5]}),
              ("quiet_zone", "udi_carrier", {"quiet_modules": 0, "hri_gap_mm": 0.1}),
              ("quiet_zone", "udi_carrier", {"quiet_modules": 3})]


def d10(spec, rng, md, case):
    base = _violations(layout_spec(spec))
    order = list(range(len(D10_NUDGES)))
    rng.shuffle(order)
    for k in order:
        kind, slot, patch = D10_NUDGES[k]
        if slot not in spec["blocks"]:
            continue
        trial = copy.deepcopy(spec)
        trial["blocks"][slot].update(patch)
        try:
            new = _violations(layout_spec(trial)) - base
        except LayoutError:
            continue
        if new and (kind != "quiet_zone" or any(v.startswith("quiet_zone") for v in new)):
            spec["blocks"][slot].update(copy.deepcopy(patch))
            return {"what": f"{kind}: {slot} {patch}", "violations": sorted(new)[:4]}
    raise SeedError("no nudge produced a geometric violation")


def h01(spec, rng, md, case):
    b = _udi_block(spec)
    els = [list(e) for e in b["gs1"]]
    hri = copy.deepcopy(els)
    i = next(k for k, (a, _) in enumerate(hri) if a == "10")
    lot = hri[i][1]
    pos = [p for p in range(len(lot) - 1) if lot[p] != lot[p + 1]]
    p = rng.choice(pos)
    hri[i][1] = lot[:p] + lot[p + 1] + lot[p] + lot[p + 2:]
    _set_hri(b, hri)
    return {"what": "HRI lot transposition", "from": lot, "to": hri[i][1]}


def h02(spec, rng, md, case):
    b = spec["blocks"]["symbols"]
    i = b["glyphs"].index("sterile_eo")
    b["glyphs"].pop(i)
    if b.get("captions"):
        b["captions"].pop(i)
    return {"what": "STERILE EO symbol removed"}


MUTATORS = {"D01": d01, "D02": d02, "D03": d03, "D04": d04, "D05": d05, "D07": d07, "D08": d08, "D11": d11,
            "D12": d12, "D13": d13, "D14": d14, "D15": d15, "D16": d16, "D17": d17, "D06": d06, "D09": d09,
            "D10": d10, "D18": d18, "D19": d19, "H01": h01, "H02": h02, **QA2_MUTATORS}


def apply(case: dict, spec: dict, md) -> dict:
    """Mutate ``spec`` in place for ``case['defect']``; returns the mutation details (ground truth)."""
    rng = random.Random(case["seed"])
    return MUTATORS[case["defect"]](spec, rng, md, case)


# ----------------------------------------------------------------------------- planning
def plan(md, seed: int, per_class: int = 90, clean_lots: int = 6, include_holdout: bool = True,
         classes: list[str] | None = None) -> list[dict]:
    """Clean cases (every variant x ``clean_lots`` ERP lots) + ``per_class`` cases per defect class,
    spread evenly over the applicable variants and their released lots. Deterministic for a seed."""
    rng = random.Random(seed)
    variants = md.variants()
    lots = {s: md.lots(s, "RELEASED") for s in md.skus}
    cases = []
    for vid in variants:
        for lot in rng.sample(lots[C.split_variant(vid)[0]], min(clean_lots, len(lots[C.split_variant(vid)[0]]))):
            cases.append({"case_id": f"CLEAN-{len(cases):05d}", "variant_id": vid, "lot": lot, "defect": None,
                          "seed": rng.randrange(1 << 30)})
    wanted = classes or [c for c, d in CLASSES.items() if include_holdout or d.group != "holdout"]
    for cid in wanted:
        dc = CLASSES[cid]
        vs = [v for v in variants if C.split_variant(v)[1] in dc.markets and C.split_variant(v)[2] in dc.packs]
        pool = {v: rng.sample(lots[C.split_variant(v)[0]], len(lots[C.split_variant(v)[0]])) for v in vs}
        n, k = 0, 0
        while n < per_class and k < max(len(p) for p in pool.values()):
            order = vs[:]
            rng.shuffle(order)
            for v in order:
                if n >= per_class:
                    break
                cases.append({"case_id": f"{cid}-{n:04d}", "variant_id": v, "lot": pool[v][k], "defect": cid,
                              "seed": rng.randrange(1 << 30)})
                n += 1
            k += 1
    return cases
