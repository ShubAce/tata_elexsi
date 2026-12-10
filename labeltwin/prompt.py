"""Prompt-to-Label - natural-language change -> schema-validated change request -> decision.

Regulatory reality is enforced by rules, not by the LLM: master data such as shelf life is
validated design data, so a request is accepted only if it references an APPROVED change order
in the QMS register whose scope matches (field, from, to - and the SKUs / market: a request that narrows
the approved scope, e.g. "for MTC-PB-3015 only" or "for the JP market only", is refused, because LabelTwin
implements exactly the approved scope). Otherwise LabelTwin refuses and says why. An accepted request is turned into a change request, its impact is computed and (with
``apply``) it is implemented by :mod:`changes` (recompile/regenerate, verify, redline). A draft
label-change record and every decision (accepted or refused) are written to the ledger.

Example: "Implement approved change CO-0002: extend shelf life from 36 to 60 months".
"""
from __future__ import annotations

import datetime as dt
import os
import re
import time

from . import config as C
from . import changes, graph, impact, ledger, llm, state
from .textfmt import fmt_counts

OUT_DIR = C.OUT / "prompt"
ERP_FIELDS = {"shelf_life_months": ("shelf life", "shelf-life", "shelf_life", "expiry period", "shelf life months"),
              "boxes_per_shipper": ("boxes per shipper", "shipper quantity", "boxes per case"),
              "units_per_box": ("units per box", "box quantity"),
              "gtin_unit": ("unit gtin",), "gtin_box": ("box gtin",), "gtin_shipper": ("shipper gtin",)}
CR_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["intent", "change_order", "field", "from_value", "to_value", "unit", "phrase_id", "market",
                 "skus", "symbol", "rationale"],
    "properties": {
        "intent": {"enum": ["master_data_change", "symbol_version_change", "phrase_change", "unsupported"]},
        "change_order": {"type": ["string", "null"]},
        "field": {"type": ["string", "null"]},
        "from_value": {"type": ["number", "null"]}, "to_value": {"type": ["number", "null"]},
        "unit": {"type": ["string", "null"]},
        "phrase_id": {"type": ["string", "null"]},
        "market": {"enum": ["EU", "US", "JP", None]},
        "skus": {"type": ["array", "null"], "items": {"type": "string", "pattern": "^MTC-PB-\\d{4}$"}},
        "symbol": {"type": ["string", "null"]},
        "rationale": {"type": "string", "maxLength": 400}}}
SYSTEM = ("You translate a labeling change request into JSON for a medical-device labeling system. intent: "
          "master_data_change for ERP / PLM master data (shelf life, quantities per box or shipper, GTINs); "
          "symbol_version_change for an ISO 15223-1 symbol version; phrase_change for approved label text (a warning "
          "phrase); unsupported otherwise. Do not invent change-order numbers or values: use null when the request "
          "does not state them. 'market' and 'skus' (e.g. MTC-PB-3015) are null unless the request limits the change "
          "to a market or to specific SKUs.")
MARKET_WORDS = {"EU": r"\bEU\b|\bEurope(?:an Union)?\b", "US": r"\bUS\b|\bUSA\b|\bUnited States\b",
                "JP": r"\bJP\b|\bJapan(?:ese)?\b"}
CO_PATTERN = re.compile(r"\bCO-\d{4}\b", re.I)
WHY_MASTER = ("LabelTwin does not change validated master data from a prompt. {what} is validated design data: "
              "changing it needs an approved design change (stability/ageing studies, design verification, "
              "risk-management update, regulatory impact assessment) recorded as a change order in the QMS. "
              "Reference the approved change order, e.g. 'Implement approved change CO-0002: extend shelf life from "
              "36 to 60 months'.")


def rules_parse(text: str) -> dict:
    """Deterministic fallback parser (regular expressions)."""
    t = text.lower()
    co = CO_PATTERN.search(text)
    skus = sorted({m.upper() for m in re.findall(r"\bMTC-PB-\d{4}\b", text, re.I)})
    mk = next((m for m, rx in MARKET_WORDS.items()
               if re.search(rf"(?:for|in|to|on)\s+(?:the\s+)?(?:{rx})|(?:{rx})\s+(?:market|only|labels?)", text, re.I)), None)
    out = {"intent": "unsupported", "change_order": co.group(0).upper() if co else None, "field": None,
           "from_value": None, "to_value": None, "unit": None, "phrase_id": None, "market": mk,
           "skus": skus or None, "symbol": None, "rationale": "rules parser"}
    nums = re.search(r"from\s+(\d+(?:\.\d+)?)\s*(?:months?)?\s+to\s+(\d+(?:\.\d+)?)", t)
    to_only = re.search(r"\bto\s+(\d+(?:\.\d+)?)\s*(months?|boxes|units)?", t)
    for fld, syns in ERP_FIELDS.items():
        if any(s in t for s in syns):
            out.update(intent="master_data_change", field=fld,
                       unit="months" if fld == "shelf_life_months" else None)
            if nums:
                out.update(from_value=float(nums.group(1)), to_value=float(nums.group(2)))
            elif to_only:
                out.update(to_value=float(to_only.group(1)))
            return out
    if re.search(r"eu rep|ec rep|authori[sz]ed[ -]rep", t):
        out.update(intent="symbol_version_change", market="EU", symbol="5.1.2")
    elif re.search(r"rbp warning|ph-warn-rbp|burst pressure warning", t):
        out.update(intent="phrase_change", phrase_id="PH-WARN-RBP")
    return out


def _norm_field(f: str | None) -> str | None:
    if not f:
        return None
    k = f.strip().lower().replace("-", " ").replace("_", " ")
    for fld, syns in ERP_FIELDS.items():
        if k == fld.replace("_", " ") or k in syns:
            return fld
    return None


def parse_checks(d: dict, text: str) -> list[str]:
    """Deterministic checks on the parsed request: grounded CO number and values, known ERP field."""
    errs = []
    co = d.get("change_order")
    if co and co.upper() not in text.upper():
        errs.append(f"change order {co} does not appear in the request (invented)")
    for k in ("from_value", "to_value"):
        v = d.get(k)
        if v is not None and not re.search(rf"(?<![\d.]){re.escape(str(int(v)) if float(v).is_integer() else str(v))}(?![\d.])", text):
            errs.append(f"{k} {v} does not appear in the request (invented)")
    if d["intent"] == "master_data_change" and _norm_field(d.get("field")) is None:
        errs.append(f"field '{d.get('field')}' is not in the ERP data dictionary")
    if _norm_field(d.get("field")) and d["intent"] != "master_data_change":
        errs.append(f"intent {d['intent']} is inconsistent with the ERP field {_norm_field(d.get('field'))}")
    if d.get("phrase_id") and d["intent"] != "phrase_change":
        errs.append(f"intent {d['intent']} is inconsistent with phrase {d['phrase_id']}")
    for sku in d.get("skus") or []:
        if sku.upper() not in text.upper():
            errs.append(f"SKU {sku} does not appear in the request (invented)")
    stated = sorted({m.upper() for m in re.findall(r"\bMTC-PB-\d{4}\b", text, re.I)})
    if stated and sorted(s.upper() for s in d.get("skus") or []) != stated:
        errs.append(f"the request names {', '.join(stated)} but the parsed scope does not")
    if d.get("market") and not re.search(MARKET_WORDS[d["market"]], text, re.I):
        errs.append(f"market {d['market']} does not appear in the request (invented)")
    return errs


def _scope_text(sc: dict) -> str:
    skus = sc.get("skus", "ALL")
    return ("all SKUs" if skus == "ALL" else ", ".join(skus)) + ", " + (f"{sc['market']} market" if sc.get("market")
                                                                         else "all markets")


def decide(d: dict) -> dict:
    """Accept or refuse the parsed request. Returns {accepted, reason, change_request}."""
    intent = d["intent"]
    if intent == "unsupported":
        return {"accepted": False, "reason": "request not understood as a label change (supported: ERP master data, "
                                             "symbol version, phrase update — each with an approved change order)"}
    co_id = d.get("change_order")
    if intent == "master_data_change":
        fld = _norm_field(d.get("field"))
        what = {"shelf_life_months": "Shelf life"}.get(fld, f"ERP field '{fld}'")
        if not co_id:
            return {"accepted": False, "reason": WHY_MASTER.format(what=what), "refusal": "no_change_order"}
    elif not co_id:
        return {"accepted": False, "reason": "every label change needs an approved change order — none referenced",
                "refusal": "no_change_order"}
    cos = state.change_orders()
    co = cos.get(co_id.upper())
    if co is None:
        return {"accepted": False, "reason": f"{co_id} is not in the QMS change-control register", "refusal": "unknown_co"}
    if co.get("status") != "APPROVED":
        return {"accepted": False, "reason": f"{co_id} is {co.get('status')} — only an APPROVED change order can be "
                                             "implemented", "refusal": "co_not_approved"}
    cid = {"CO-0001": "C1", "CO-0002": "C2", "CO-0003": "C3"}.get(co_id.upper())
    if cid is None:
        return {"accepted": False, "reason": f"{co_id} is approved but has no implementation recipe in this PoC",
                "refusal": "no_recipe"}
    cr = changes.change_request_for(cid)
    sc = co.get("scope", {})
    if intent != sc.get("kind"):
        return {"accepted": False, "reason": f"{co_id} approves a {sc.get('kind')}, the request is a {intent}",
                "refusal": "scope_mismatch"}
    bad = []
    if intent == "master_data_change":
        fld = _norm_field(d.get("field"))
        if fld != sc.get("field"):
            bad.append(f"field {fld} vs approved {sc.get('field')}")
        for k, sk in (("from_value", "from"), ("to_value", "to")):
            if d.get(k) is not None and float(d[k]) != float(sc[sk]):
                bad.append(f"{sk} {d[k]:g} vs approved {sc[sk]}")
    narrow = []
    req_skus = sorted(x.upper() for x in d.get("skus") or [])
    co_skus = sc.get("skus", "ALL")
    if req_skus and (co_skus == "ALL" or sorted(co_skus) != req_skus):
        narrow.append(f"the request is limited to {', '.join(req_skus)}, {co_id} approves "
                      f"{'all SKUs' if co_skus == 'ALL' else ', '.join(co_skus)}")
    if d.get("market") and d["market"] != sc.get("market"):
        narrow.append(f"the request is limited to the {d['market']} market, {co_id} approves "
                      f"{sc['market'] + ' only' if sc.get('market') else 'all markets'}")
    if bad or narrow:
        return {"accepted": False, "reason": f"request does not match {co_id}: " + "; ".join(bad + narrow) +
                (" — LabelTwin implements exactly the approved scope; a narrower change needs a change order that "
                 "says so" if narrow else ""), "refusal": "scope_mismatch"}
    what = (f"{sc.get('field')} {sc.get('from')} -> {sc.get('to')}, " if intent == "master_data_change" else
            f"symbol {sc.get('symbol')} -> {sc.get('to_pack')}, " if intent == "symbol_version_change" else
            f"{sc.get('phrase_id')} -> v{sc.get('to_version')}, " if intent == "phrase_change" else "")
    return {"accepted": True, "reason": f"{co_id} is APPROVED and the request matches its full scope ({what}"
                                        f"{_scope_text(sc)})", "change_request": cr}


def run(text: str, provider: str | None = None, apply: bool = False, workers: int | None = None) -> dict:
    """Full prompt flow; returns the outcome (also written to out/prompt/ and the ledger)."""
    t0 = time.perf_counter()
    call = llm.run_json("prompt_to_change", SYSTEM, f"Request: {text}", CR_SCHEMA, lambda: rules_parse(text),
                        lambda d: parse_checks(d, text), provider=provider)
    parsed = dict(call.data)
    parsed["field"] = _norm_field(parsed.get("field")) or parsed.get("field")
    dec = decide(parsed)
    res = {"prompt": text, "parsed": parsed, "llm": call.provenance(), "accepted": dec["accepted"],
           "reason": dec["reason"], "refusal": dec.get("refusal"), "ts": C.utc_now()}
    if not dec["accepted"]:
        ledger.append("rejected", {"object": "prompt change request", "prompt": text, "parsed": parsed,
                                   "reason": dec["reason"], "llm": call.provenance()},
                      actor={"type": "agent", "id": "Author agent (prompt-to-label)"})
    else:
        cr = dec["change_request"]
        res["change_request"] = cr
        imp = impact.assess(cr, G=graph.build())
        res["impact"] = {k: v for k, v in imp.items() if k != "elements"}
        if apply:
            apply_decision(res, workers=workers)
    res["machine_s"] = round(time.perf_counter() - t0, 2)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S-%f")[:-3]
    path = OUT_DIR / f"prompt_{stamp}.json"
    try:                                    # out/ may live outside the project (sandbox, tests)
        res["file"] = os.path.relpath(path, C.ROOT).replace("\\", "/")
    except ValueError:                      # another drive (Windows)
        res["file"] = str(path)
    C.write_json(path, res)
    return res


def apply_decision(res: dict, workers: int | None = None) -> dict:
    """Implement an ACCEPTED decision of :func:`run` (no second LLM parse). The change order is
    checked again by :func:`changes.implement`; the result is added to ``res`` and returned."""
    if not res.get("accepted") or not res.get("change_request"):
        raise changes.ChangeRefused("only an accepted prompt decision can be implemented")
    cr = res["change_request"]
    rec = changes.implement(cr, workers=workers, source="Prompt-to-Label", provenance=res.get("llm"))
    r = rec["result"]
    if r.get("outcome"):                    # a shelf-life change explains itself (no new artwork)
        res["outcome"] = r["outcome"]
    else:
        n = r["compiled"]
        res["outcome"] = (f"{n} new label version{'' if n == 1 else 's'} compiled, verified "
                          f"{fmt_counts(r['verdicts'])}, redlined against the previous versions")
    res["timing_s"] = rec["timing_s"]
    res["change_record"] = _draft_record(cr, res, rec)
    return res


def _draft_record(cr: dict, res: dict, rec: dict) -> dict:
    """Draft label-change record (LCR) for RA/QA review - the implementation side of the change order."""
    imp = rec["impact"]
    draft = {"record_id": f"LCR-{cr['change_id']}", "status": "DRAFT — pending RA/QA e-signature",
             "change_order": cr["change_order"], "title": cr["title"], "requested_by_prompt": res["prompt"],
             "parsed_by": res["llm"]["provider"], "affected": {"variants": imp["variant_count"],
                                                              "by_market": imp["by_market"]},
             "artwork_change": imp["artwork_change"], "udi_di_change": imp["udi_di_change"],
             "outcome": res["outcome"], "actions": [a["title"] for a in imp["actions"] if a["required"]],
             "machine_time_s": rec["timing_s"]["total"]}
    ledger.append("note", {"object": "draft label-change record", **draft},
                  actor={"type": "agent", "id": "Author agent (prompt-to-label)"})
    C.write_json(OUT_DIR / f"{draft['record_id']}.json", draft)
    return draft
