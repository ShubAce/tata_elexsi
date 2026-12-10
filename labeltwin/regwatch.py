"""Reg-Watch agent - regulatory notice -> structured rule delta -> RA approval -> change request.

A notice (``data/reg_updates/*.md``: short paraphrased summaries) is summarised by the LLM into
a *delta* that must validate against :data:`DELTA_SCHEMA` and pass deterministic checks:
grounding (every symbol id, glyph and date the delta claims must occur in the notice text),
consistency (a symbol change must hit a symbol of the library and have label impact; a process
requirement must not) and target resolution (the new symbol-pack version is looked up in the
versioned symbol library, never taken from the LLM). On failure the deterministic rules extractor
is used and the reason is recorded. A simulated RA e-signature approves the delta; a symbol
change then becomes change C1 (CO-0001) and is implemented by :mod:`changes`.

Rule-pack cross-check (:func:`rule_crosscheck`): a dated delta (``transition_end``) is compared with every
rule-pack parameter whose basis cites the same instrument (e.g. Implementing Decision (EU) 2026/1231), so
a corrigendum that moves a date is either confirmed as already encoded or turned into a rule-pack update
proposal for RA. ``transition_end`` is the LAST day the old form is acceptable: a notice that says
"withdrawn from D" ends the window the day before D (a rule check rejects D itself).
"""
from __future__ import annotations

import datetime as dt
import re
import time
from pathlib import Path

from . import config as C
from . import ledger, llm, state
from .rules import PACK_FILES, load_pack, load_symbol_packs

NOTICES = C.DATA / "reg_updates"
OUT_DIR = C.OUT / "regwatch"
MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], 1)}
DELTA_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["notice_id", "change_type", "summary", "jurisdictions", "instrument", "label_content_impact",
                 "affected_symbols", "glyph_change", "effective_date", "transition_end", "proposed_actions",
                 "confidence"],
    "properties": {
        "notice_id": {"type": "string", "pattern": "^RW-\\d{3}$"},
        "change_type": {"enum": ["symbol_version_change", "rule_change", "process_requirement", "no_label_impact"]},
        "summary": {"type": "string", "minLength": 20, "maxLength": 600},
        "jurisdictions": {"type": "array", "items": {"enum": ["EU", "US", "JP", "GLOBAL"]}, "minItems": 1},
        "instrument": {"type": "string", "minLength": 3},
        "label_content_impact": {"type": "boolean"},
        "affected_symbols": {"type": "array", "items": {"type": "string", "pattern": "^5\\.\\d+\\.\\d+$"}},
        "glyph_change": {"anyOf": [{"type": "null"}, {"type": "object", "additionalProperties": False,
                                                      "required": ["from", "to"],
                                                      "properties": {"from": {"type": "string"},
                                                                     "to": {"type": "string"}}}]},
        "effective_date": {"type": ["string", "null"], "pattern": "^\\d{4}-\\d{2}(-\\d{2})?$"},
        "transition_end": {"type": ["string", "null"], "pattern": "^\\d{4}-\\d{2}-\\d{2}$"},
        "proposed_actions": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
        "confidence": {"enum": ["high", "medium", "low"]}}}


def list_notices() -> list[dict]:
    out = []
    for p in sorted(NOTICES.glob("RW-*.md")):
        head, _, body = p.read_text(encoding="utf-8").partition("\n---\n")
        meta = {k.strip(): v.strip() for k, _, v in (ln.partition(":") for ln in head.splitlines()) if k.strip()}
        out.append({**meta, "file": p.name, "path": str(p), "body": body.strip(), "sha256": C.sha256_file(p)})
    return out


def get_notice(notice_id: str) -> dict:
    for n in list_notices():
        if n["id"] == notice_id:
            return n
    raise KeyError(f"notice {notice_id} not found in {NOTICES}")


def _dates(text: str) -> list[str]:
    """Dates written in the notice as ISO strings (day-month-year words, YYYY-MM-DD, 'March 2025')."""
    out = []
    for d, m, y in re.findall(r"\b(\d{1,2}) (" + "|".join(MONTHS) + r") (\d{4})\b", text, re.I):
        out.append(dt.date(int(y), MONTHS[m.lower()], int(d)).isoformat())
    out += re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text)
    for m, y in re.findall(r"\b(" + "|".join(MONTHS) + r") (\d{4})\b", text, re.I):
        out.append(f"{y}-{MONTHS[m.lower()]:02d}")
    return out


def rules_delta(n: dict) -> dict:
    """Deterministic extractor (fallback): keywords, symbol ids, glyph names and dates in the text."""
    text = n["body"]
    syms = sorted(set(re.findall(r"\bsymbol (5\.\d+\.\d+)\b", text)))
    glyphs = re.findall(r'"([A-Z]{2} REP)"', text)
    juris = [j for j, rx in (("EU", r"European Union|\bEU\b|MDR"), ("US", r"\bFDA\b|21 CFR"),
                             ("JP", r"Japan|MHLW|PMDA")) if re.search(rx, text)] or ["GLOBAL"]
    dates = _dates(text)
    if syms and len(set(glyphs)) >= 2:                 # two different glyphs: the symbol itself changes
        kind, impact = "symbol_version_change", True
    elif re.search(r"\b820\.45\b|inspect", text) and re.search(r"no change to the label content|process", text, re.I):
        kind, impact = "process_requirement", False
    elif re.search(r"\bcorrigendum\b|\bcorrects?\b", text, re.I):
        kind, impact = "rule_change", False          # a date / parameter of an encoded rule changes, not the label
    elif re.search(r"does not change the information on the label|no change to the label", text, re.I):
        kind, impact = "no_label_impact", False
    else:
        kind, impact = "rule_change", True
    until = [d for m in re.finditer(r"\buntil (\d{1,2} \w+ \d{4})", text) for d in _dates(m.group(1)) if d > "2030"]
    trans = until or [d for d in dates if len(d) == 10 and ("withdrawn" in text and d > "2030")]
    month = [d for d in dates if len(d) == 7]
    eff = re.search(r"(?:takes effect|take effect|entered into force|enters into force|in force since|effective|applies "
                    r"from|apply from)[^.]*?\b(\d{1,2} \w+ \d{4})", text, re.I)
    eff_date = _dates(eff.group(1))[0] if eff and _dates(eff.group(1)) else None
    full = [d for d in dates if len(d) == 10 and d not in trans]
    swap = re.search(r'reads "([A-Z]{2} REP)" instead of "([A-Z]{2} REP)"', text)
    if swap:
        gchange = {"from": swap.group(2), "to": swap.group(1)}
    else:
        uniq = list(dict.fromkeys(glyphs))
        gchange = {"from": uniq[0], "to": uniq[1]} if len(uniq) >= 2 else None
    actions = {"symbol_version_change": ["adopt the amended symbol-pack version for new label versions",
                                         "re-verify and recompile affected labels", "decide disposition of existing stock"],
               "process_requirement": ["confirm Verify reports + e-signatures record date and name of the inspector",
                                       "update labeling SOP references"],
               "no_label_impact": ["no label change — inform RA / UDI coordinator"],
               "rule_change": ["draft a rule-pack update for RA review"]}[kind]
    first = re.split(r"(?<=\.)\s", text, maxsplit=1)[0]
    if kind == "rule_change" and re.search(r"\bcorrigendum\b", text, re.I) and n.get("published"):
        eff_date = str(n["published"])               # a correction applies from its publication
    return {"notice_id": n["id"], "change_type": kind, "summary": first[:600], "jurisdictions": juris,
            "instrument": n.get("instrument", ""), "label_content_impact": impact,
            "affected_symbols": syms if kind == "symbol_version_change" else [],
            "glyph_change": gchange if kind == "symbol_version_change" else None,
            "effective_date": eff_date or (full[0] if full else month[0] if month else None),
            "transition_end": trans[0] if trans else None, "proposed_actions": actions, "confidence": "medium"}


def check_delta(delta: dict, n: dict) -> list[str]:
    """Deterministic checks on any delta (LLM or rules): grounding, consistency, library membership."""
    errs, text = [], n["body"] + "\n" + n.get("instrument", "")
    if delta["notice_id"] != n["id"]:
        errs.append(f"notice id {delta['notice_id']} != {n['id']}")
    lib = set(load_symbol_packs()["packs"]["ISO15223-1:2021"]["symbols"])
    for s in delta["affected_symbols"]:
        if s not in lib:
            errs.append(f"symbol {s} is not in the symbol library")
        if s not in text:
            errs.append(f"symbol {s} is not mentioned in the notice (ungrounded)")
    g = delta.get("glyph_change")
    if g:
        for v in (g["from"], g["to"]):
            if v not in text:
                errs.append(f"glyph '{v}' is not in the notice text (ungrounded)")
        if g["from"] == g["to"]:
            errs.append("glyph change has identical 'from' and 'to'")
    for key in ("effective_date",):
        if delta.get(key) and not any(d.startswith(delta[key]) or delta[key].startswith(d) for d in _dates(text)) \
                and delta[key] != n.get("published"):
            errs.append(f"{key} {delta[key]} does not occur in the notice (ungrounded)")
    pub = str(n.get("published") or "")
    eff = str(delta.get("effective_date") or "")
    if eff and pub and eff[:len(pub)] < pub[:len(eff)]:
        errs.append(f"effective_date {eff} is before the publication date {pub} (an adoption date is not an "
                    "entry into force)")
    if g and any("XX" in v for v in (g["from"], g["to"])):
        errs.append("'XX' is the jurisdiction placeholder of ISO 15223-1 5.1.2, never a printed glyph")
    if any(re.search(r"\bXX[ -]?REP\b", a) for a in delta.get("proposed_actions", [])):
        errs.append("a proposed action targets 'XX REP' — XX is replaced per jurisdiction (EU REP for the EU)")
    known = set(_dates(text))
    for key in ("transition_end",):
        if delta.get(key) and delta[key] not in known:
            errs.append(f"{key} {delta[key]} does not occur in the notice (ungrounded)")
    gone = {d for m in re.finditer(r"withdrawn from (\d{1,2} \w+ \d{4})", text) for d in _dates(m.group(1))}
    if delta.get("transition_end") in gone:
        errs.append(f"transition_end {delta['transition_end']} is the withdrawal date (first day WITHOUT presumption of "
                    "conformity) — the last day of acceptance is the day before")
    if delta["change_type"] == "symbol_version_change" and (not delta["affected_symbols"] or not delta["label_content_impact"]):
        errs.append("a symbol change must name library symbols and have label-content impact")
    if delta["change_type"] in ("process_requirement", "no_label_impact") and delta["label_content_impact"]:
        errs.append(f"{delta['change_type']} cannot have label-content impact")
    return errs


def resolve_target(delta: dict, market: str = "EU") -> dict | None:
    """Symbol-pack version that implements the delta - looked up in the versioned library."""
    if delta["change_type"] != "symbol_version_change":
        return None
    sp = load_symbol_packs()
    cur = state.active()["symbol_pack"][market]
    for name, pack in sp["packs"].items():
        if pack.get("base") and any(s in pack.get("overrides", {}) for s in delta["affected_symbols"]):
            return {"market": market, "symbols": delta["affected_symbols"], "from_pack": cur, "to_pack": name,
                    "already_active": cur == name, "transition_note": pack.get("transition_note")}
    return None


def _date_params(params: dict, path: str = "") -> list[tuple[str, str, str]]:
    """(parameter path, date, basis text) of every ``accepted_until`` in nested clause parameters."""
    out = []
    for k, v in params.items():
        if isinstance(v, dict):
            if "accepted_until" in v:
                out.append((f"{path}{k}.accepted_until", str(v["accepted_until"]), str(v.get("basis", ""))))
            out += _date_params(v, f"{path}{k}.")
    return out


def rule_crosscheck(delta: dict, n: dict) -> dict | None:
    """Compare the delta's ``transition_end`` with the rule-pack parameters citing the same instrument."""
    end = delta.get("transition_end")
    refs = sorted(set(re.findall(r"\b(20\d{2}/\d{3,5})\b", n.get("instrument", "") + " " + n["body"])))
    if not end or not refs:
        return None
    rows = []
    for pid in PACK_FILES:
        pk = load_pack(pid)
        for cl in pk.clauses:
            for path, val, basis in _date_params(cl.params):
                if any(r in basis for r in refs):
                    rows.append({"pack": pid, "version": pk.version, "clause": cl.id, "ref": cl.ref, "param": path,
                                 "encoded": val, "notice": end, "consistent": val == end})
    if not rows:
        return None
    ok = all(r["consistent"] for r in rows)
    r0 = rows[0]
    return {"instrument_refs": refs, "params": rows, "consistent": ok,
            "summary": (f"rule pack {r0['pack']} {r0['version']} already encodes {end} ({r0['ref']}: {r0['param']})"
                        if ok else f"rule pack {r0['pack']} {r0['version']} encodes {r0['encoded']}, the notice says "
                                   f"{end} — draft a rule-pack update ({r0['ref']}) for RA review")}


def process(notice_id: str, provider: str | None = None) -> dict:
    """Summarise one notice into a validated delta (LLM or rules) and propose the follow-up."""
    t0 = time.perf_counter()
    n = get_notice(notice_id)
    prompt = (f"Notice {n['id']} ({n.get('instrument')}):\n{n['body']}\n\nReturn the regulatory delta for a medical-"
              "device labeling team as JSON. change_type: symbol_version_change if an ISO 15223-1 symbol changes; "
              "process_requirement if only processes/records change; no_label_impact if label content is unaffected; "
              "rule_change otherwise (also for a corrigendum that corrects a date of an instrument). Use ISO dates "
              "(YYYY-MM-DD or YYYY-MM); effective_date = date of entry into force or application (never an adoption date "
              "before publication; a corrigendum applies from its publication); transition_end = the LAST day on which "
              "the old form is still acceptable (if the notice says 'withdrawn from D', the day before D), else null. "
              "In ISO 15223-1 symbol 5.1.2 'XX' is only a jurisdiction placeholder - "
              "never propose 'XX REP'; for the EU the symbol is 'EU REP'. Only use identifiers and dates that appear in "
              "the notice.")
    call = llm.run_json("regwatch_delta", "You are a regulatory-affairs analyst. Answer with JSON only.", prompt,
                        DELTA_SCHEMA, lambda: rules_delta(n), lambda d: check_delta(d, n), provider=provider)
    delta = call.data
    target = resolve_target(delta)
    rc = rule_crosscheck(delta, n)
    proposal = ("no label change — record and close" if not target else
                f"already adopted: {target['to_pack']} is active for {target['market']}" if target["already_active"]
                else f"CO-0001 / change C1: adopt {target['to_pack']} for {target['market']} new label versions")
    if rc and not target:
        proposal = ("no label change — " + rc["summary"] + " — record and close" if rc["consistent"] else
                    "rule-pack update proposed: " + rc["summary"])
    res = {"notice": {k: n[k] for k in ("id", "source", "instrument", "published", "file", "sha256")},
           "delta": delta, "rule_errors": call.rule_errors, "llm": call.provenance(), "target": target,
           "rule_check": rc, "proposal": proposal, "machine_s": round(time.perf_counter() - t0, 2)}
    ledger.append("regwatch", {"notice_id": n["id"], "notice_sha256": n["sha256"], "change_type": delta["change_type"],
                               "label_content_impact": delta["label_content_impact"], "target": target,
                               "rule_check": {k: rc[k] for k in ("consistent", "summary")} if rc else None,
                               "llm": call.provenance()}, actor={"type": "agent", "id": "Reg-Watch agent"})
    C.write_json(OUT_DIR / f"{n['id']}_delta.json", res)
    return res


def approve(notice_id: str, user: str = "RA reviewer (simulated)") -> dict:
    """Simulated RA e-signature on the delta; a symbol change approves its change order (CO-0001)."""
    p = OUT_DIR / f"{notice_id}_delta.json"
    if not p.exists():
        raise FileNotFoundError(f"process {notice_id} first")
    res = C.read_json(p)
    co = None
    if res["target"]:
        co = state.approve_change_order("CO-0001", user, origin=notice_id)
    ledger.append("approved", {"object": f"regulatory delta {notice_id}", "change_order": "CO-0001" if co else None,
                               "decision": "approved", "delta_type": res["delta"]["change_type"],
                               "approval_sha256": co.get("approval_sha256") if co else None,
                               "note": "demo: simulated RA e-signature"},
                  actor=ledger.e_signature(user, "Regulatory Affairs", "Approved — regulatory delta"))
    res["approved"] = {"by": user, "change_order": "CO-0001" if co else None}
    C.write_json(p, res)
    return res


def implement(notice_id: str, workers: int | None = None, approve_labels: bool = False) -> dict:
    """Approved symbol delta -> change C1 (recompile, verify, redline) via :mod:`changes`."""
    from . import changes
    res = C.read_json(OUT_DIR / f"{notice_id}_delta.json")
    if not res.get("approved"):
        raise changes.ChangeRefused(f"delta {notice_id} is not approved by RA")
    if not res["target"]:
        raise changes.ChangeRefused(f"{notice_id} has no label-content impact — nothing to implement")
    cr = changes.change_request_for("C1")
    cr["detail"]["from_pack"] = res["target"]["from_pack"]
    return changes.implement(cr, workers=workers, source=f"Reg-Watch {notice_id}", provenance=res["llm"],
                             approve=approve_labels)


def notice_path(notice_id: str) -> Path:
    return Path(get_notice(notice_id)["path"])
