"""Prompt-to-Label (Studio page /prompt): plain-language change requests and GenAI phrase drafting.

Change request - the Author agent (local LLM, Gemini or rules) turns a prompt into a schema-validated change
request; the DECISION is made by rules against the QMS change-order register (:mod:`labeltwin.prompt`): only an
APPROVED change order whose scope matches is accepted, everything else is refused with the reason. An accepted
request for CO-0002 is implemented as change C2 (``cockpit.jobs implement-prompt <decision file>``, a child
process) and released with simulated RA + QA e-signatures.

GenAI drafting (:mod:`labeltwin.authoring`) - a new warning in EN + DE/FR/IT/ES/JA that stays PENDING until RA
(source) and linguists (translations) e-sign; a preview compiles only approved phrases.

Every language task takes ``provider`` from the request body and returns its provenance (``core.provenance``).
"""
from __future__ import annotations

import functools
import os
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from labeltwin import authoring, changes, llm, prompt, state
from labeltwin import config as C

from .. import core, jobs

router = APIRouter(prefix="/api/prompt", tags=["prompt"])

# ----------------------------------------------------------------------------- constants
EXAMPLES = [
    {"id": "no-co", "label": "No change order", "hint": "validated master data, no change order",
     "text": "Extend the shelf life of the PTCA balloon catheter to 60 months"},
    {"id": "co-0002", "label": "Approved CO-0002", "hint": "the full approved scope",
     "text": "Implement approved change CO-0002: extend shelf life from 36 to 60 months"},
    {"id": "wrong-value", "label": "Wrong value", "hint": "a value the change order did not approve",
     "text": "Implement approved change CO-0002: extend shelf life from 36 to 72 months"},
    {"id": "in-review", "label": "CO in review", "hint": "a change order that is not approved yet",
     "text": "Implement CO-0004: change the shipper quantity from 10 to 12 boxes"},
    {"id": "narrowed", "label": "Narrowed scope", "hint": "narrower than the approved scope",
     "text": "Implement approved change CO-0002: extend shelf life from 36 to 60 months for MTC-PB-3015 only"},
]
CANONICAL = {"CO-0002": EXAMPLES[1]["text"]}      # request wording that matches the approved scope exactly
FIELD_UNIT = {"shelf_life_months": "months", "boxes_per_shipper": "boxes", "units_per_box": "units"}
PREVIEWS = [{"label": "US box", "variant_id": "MTC-PB-3015_US_BOX"},
            {"label": "JP box", "variant_id": "MTC-PB-3015_JP_BOX"},
            {"label": "EU box", "variant_id": "MTC-PB-3015_EU_BOX"}]
DEFAULT_REQUEST = "Add a warning not to use the catheter with power injectors."
LANG_NAMES = {"en": "English", "de": "German", "fr": "French", "it": "Italian", "es": "Spanish", "ja": "Japanese"}
INTENT_LABEL = {"master_data_change": "ERP master data change", "symbol_version_change": "Symbol version change",
                "phrase_change": "Approved phrase change", "unsupported": "Not a supported label change"}
KIND_LABEL = {"master_data_change": "master data", "symbol_version_change": "symbol version",
              "phrase_change": "phrase"}
CHANGE_FOR_CO = {"CO-0001": "C1", "CO-0002": "C2", "CO-0003": "C3"}     # implementation recipes (prompt.decide)
CHANGE_PAGE = {"C1": "/reg-watch", "C2": "/prompt", "C3": "/translation-qa"}
GATE = (("intent", "Understood as a label change"),
        ("co_ref", "References a change order"),
        ("register", "Listed in the QMS register"),
        ("approved", "Change order is APPROVED"),
        ("scope", "Matches the approved scope"))
FAILED_AT = {"no_change_order": "co_ref", "unknown_co": "register", "co_not_approved": "approved",
             "no_recipe": "recipe", "scope_mismatch": "scope"}
DECISION_ID = re.compile(r"^prompt_\d{8}-\d{6}-\d{3}$")
C2_EXPECTED_S = 18


# ----------------------------------------------------------------------------- request bodies
class InterpretBody(BaseModel):
    text: str
    provider: str | None = None


class ImplementBody(BaseModel):
    decision_id: str | None = None


class DraftBody(BaseModel):
    request: str
    provider: str | None = None


class ApproveBody(BaseModel):
    lang: str


class PreviewBody(BaseModel):
    variant: str


# ----------------------------------------------------------------------------- helpers
def _refused(message: str) -> HTTPException:
    """A refusal (409) with a readable message - like the engine's ChangeRefused, without a server traceback."""
    return HTTPException(409, {"refused": True, "message": message})


def _clean_text(text: str, what: str, limit: int) -> str:
    t = " ".join((text or "").split())
    if not t:
        raise HTTPException(422, f"{what} is empty")
    if len(t) > limit:
        raise HTTPException(422, f"{what} is longer than {limit} characters")
    return t


def _project_path(path: Path) -> str:
    """Project-relative path like the engine stores it (``os.path.relpath``, as changes.py does); absolute on
    another drive."""
    try:
        return os.path.relpath(path, C.ROOT).replace("\\", "/")
    except ValueError:
        return str(path)


def _scope_text(sc: dict) -> str:
    k = sc.get("kind", "")
    if k == "master_data_change":
        skus = "all SKUs" if sc.get("skus", "ALL") == "ALL" else ", ".join(sc.get("skus") or [])
        return f"{sc.get('system', 'ERP')} {sc.get('field')} {sc.get('from')} → {sc.get('to')} · {skus}"
    if k == "symbol_version_change":
        return f"{sc.get('market')} symbol {sc.get('symbol')} → {sc.get('to_pack')}"
    if k == "phrase_change":
        return f"{sc.get('phrase_id')} → v{sc.get('to_version')}"
    return k


def _status_tone(status: str | None) -> str:
    s = (status or "").upper()
    return "pass" if s == "APPROVED" else "fail" if "INVALID" in s else "warn" if "REVIEW" in s else "neutral"


def _register(cos: dict[str, dict], chg: dict[str, dict]) -> list[dict]:
    out = []
    for co_id, co in cos.items():
        sc = co.get("scope", {})
        cid = CHANGE_FOR_CO.get(co_id)
        rec = chg.get(cid) if cid else None
        out.append({
            "id": co_id, "title": co.get("title"), "type": co.get("type"), "origin": co.get("origin"),
            "status": co.get("status"), "tone": _status_tone(co.get("status")),
            "kind": sc.get("kind"), "kind_label": KIND_LABEL.get(sc.get("kind"), sc.get("kind")),
            "scope_text": _scope_text(sc), "scope": sc, "effectivity": co.get("effectivity"),
            "approved_on": co.get("approved_on"), "approved_by": co.get("approved_by"),
            "approvals": co.get("approvals") or [], "evidence": co.get("evidence") or [],
            "disposition": co.get("disposition_of_existing_stock"), "approval_problem": co.get("approval_problem"),
            "change_id": cid, "change_page": CHANGE_PAGE.get(cid) if cid else None,
            "change_status": None if not rec else "released" if str(rec.get("status", "")).startswith("approved")
            else "implemented"})
    return out


# ----------------------------------------------------------------------------- decisions (prompt -> change request)
def _interpret(text: str, provider: str) -> dict:
    """Run the Author agent + the rules decision; the decision is written to out/prompt/ (and refusals to the
    ledger) by :func:`labeltwin.prompt.run`."""
    return prompt.run(text, provider=provider)


def _spans(text: str, p: dict) -> list[dict]:
    """Where each extracted value sits in the prompt - the grounding that ``prompt.parse_checks`` enforces
    (change-order ids, numbers, SKUs and markets must appear in the request)."""
    spans: list[dict] = []

    def add(m: re.Match | None, key: str, label: str) -> bool:
        if not m or m.end() <= m.start():
            return False
        if any(s["start"] < m.end() and m.start() < s["end"] for s in spans):
            return False
        spans.append({"start": m.start(), "end": m.end(), "key": key, "label": label})
        return True

    if p.get("change_order"):
        add(re.search(re.escape(str(p["change_order"])), text, re.I), "change_order", "change order")
    fld = p.get("field")
    if fld:
        syns = sorted(set(prompt.ERP_FIELDS.get(fld, ())) | {str(fld).replace("_", " ")}, key=len, reverse=True)
        for s in syns:
            if add(re.search(re.escape(s), text, re.I), "field", "ERP field"):
                break
    if p.get("intent") == "symbol_version_change":
        add(re.search(r"eu rep|ec rep|authori[sz]ed[ -]rep\w*", text, re.I), "symbol", "symbol")
    if p.get("intent") == "phrase_change":
        rx = r"rbp warning|burst pressure warning" + (f"|{re.escape(p['phrase_id'])}" if p.get("phrase_id") else "")
        add(re.search(rx, text, re.I), "phrase", "phrase")
    pos = 0
    for k, lab in (("from_value", "from"), ("to_value", "to")):
        v = p.get(k)
        if v is None:
            continue
        try:
            s = str(int(v)) if float(v).is_integer() else str(v)
        except (TypeError, ValueError):
            continue
        m = re.compile(rf"(?<![\d.]){re.escape(s)}(?![\d.])").search(text, pos)
        if add(m, k, lab) and m:
            pos = m.end()
    for sku in p.get("skus") or []:
        add(re.search(re.escape(str(sku)), text, re.I), "skus", "SKU scope")
    mk = p.get("market")
    if mk in prompt.MARKET_WORDS:
        add(re.search(prompt.MARKET_WORDS[mk], text, re.I), "market", "market scope")
    return sorted(spans, key=lambda s: s["start"])


def _failed_step(d: dict) -> str | None:
    if d.get("accepted"):
        return None
    if (d.get("parsed") or {}).get("intent") == "unsupported":
        return "intent"
    return FAILED_AT.get(d.get("refusal") or "", "intent" if not d.get("refusal") else "scope")


def _gate(d: dict, cos: dict[str, dict]) -> list[dict]:
    """The decision order of :func:`labeltwin.prompt.decide` as steps; the failing step is the one the engine
    refused at (its refusal code) and carries the engine's own reason."""
    p = d.get("parsed") or {}
    co_id = str(p.get("change_order") or "").upper() or None
    co = cos.get(co_id) if co_id else None
    reason = d.get("reason") or ""
    failed = _failed_step(d)
    steps = list(GATE)
    if failed == "recipe":
        steps.insert(4, ("recipe", "Has an implementation recipe"))
    keys = [k for k, _ in steps]
    fi = keys.index(failed) if failed in keys else len(steps)
    status_at = re.match(r"\S+ is (.+?) [-—] only an APPROVED", reason)     # " - " in records before 7 Dec 2026
    scope_why = re.match(r"request does not match [^:]+: (.*)", reason)

    def detail(key: str, st: str) -> str:
        if st == "skip":
            return "not reached"
        if key == "intent":
            return INTENT_LABEL.get(p.get("intent"), str(p.get("intent"))) if st == "pass" else \
                "supported: ERP master data, symbol version, phrase update"
        if key == "co_ref":
            return co_id if st == "pass" and co_id else "none referenced"
        if key == "register":
            return ((co or {}).get("title") or co_id or "") if st == "pass" else f"{co_id} is not in the register"
        if key == "approved":
            if st == "pass":
                on = (co or {}).get("approved_on")
                return "APPROVED" + (f" on {on}" if on else "")
            return f"{status_at.group(1) if status_at else (co or {}).get('status', 'not approved')} — only an " \
                   "APPROVED change order can be implemented"
        if key == "recipe":
            return reason
        if key == "scope":
            if st == "pass":
                sc = (co or {}).get("scope", {})
                return _scope_text(sc) + (f" · {sc['market']} only" if sc.get("market") else " · all markets")
            return (re.split(r" [-—] LabelTwin", scope_why.group(1))[0] if scope_why else reason).strip()
        return ""

    out = []
    for i, (key, label) in enumerate(steps):
        st = "pass" if i < fi else "fail" if i == fi else "skip"
        out.append({"key": key, "label": label, "status": st, "detail": detail(key, st)})
    return out


def _num(v) -> str:
    try:
        return f"{float(v):g}"
    except (TypeError, ValueError):
        return str(v)


def _scope_check(d: dict, cos: dict[str, dict], gate: list[dict]) -> dict | None:
    """The scope comparison of :func:`labeltwin.prompt.decide`, row by row: what the request asks for next to what
    the referenced change order approves (``match`` / ``mismatch``). Only the checks the engine makes are listed
    (change type; field and values for master data; SKU and market limits); a value the request does not state is
    covered by the approval (``as approved``). ``reached`` is False when the gate stopped before the scope step."""
    p = d.get("parsed") or {}
    co_id = str(p.get("change_order") or "").upper() or None
    co = cos.get(co_id) if co_id else None
    if not co:
        return None
    sc = co.get("scope", {})
    kind, intent = sc.get("kind"), p.get("intent")
    step = next((s for s in gate if s["key"] == "scope"), None)
    reached = bool(step and step["status"] != "skip")
    rows = [{"key": "kind", "label": "Type", "request": KIND_LABEL.get(intent, str(intent)),
             "approved": KIND_LABEL.get(kind, str(kind)), "status": "match" if intent == kind else "mismatch"}]
    if intent == kind:
        if kind == "master_data_change":
            fld = prompt._norm_field(p.get("field")) or p.get("field")
            unit = f" {FIELD_UNIT[sc.get('field')]}" if sc.get("field") in FIELD_UNIT else ""
            rows.append({"key": "field", "label": "ERP field", "request": fld or "not stated",
                         "approved": sc.get("field"), "status": "match" if fld == sc.get("field") else "mismatch"})
            for k, sk, lab in (("from_value", "from", "From"), ("to_value", "to", "To")):
                v = p.get(k)
                ok = v is None or float(v) == float(sc.get(sk))
                rows.append({"key": sk, "label": lab, "request": "as approved" if v is None else f"{_num(v)}{unit}",
                             "approved": f"{_num(sc.get(sk))}{unit}", "status": "match" if ok else "mismatch"})
        req_skus = sorted(str(x).upper() for x in p.get("skus") or [])
        co_skus = sc.get("skus", "ALL")
        rows.append({"key": "skus", "label": "SKUs", "request": ", ".join(req_skus) if req_skus else "not limited",
                     "approved": "all SKUs" if co_skus == "ALL" else ", ".join(co_skus),
                     "status": "mismatch" if req_skus and (co_skus == "ALL" or sorted(co_skus) != req_skus)
                     else "match"})
        mk = p.get("market")
        rows.append({"key": "market", "label": "Markets", "request": f"{mk} only" if mk else "not limited",
                     "approved": f"{sc['market']} only" if sc.get("market") else "all markets",
                     "status": "mismatch" if mk and mk != sc.get("market") else "match"})
    return {"change_order": co_id, "title": co.get("title"), "status": co.get("status"), "reached": reached,
            "rows": rows}


def _headline(d: dict) -> str:
    p = d.get("parsed") or {}
    co_id = str(p.get("change_order") or "").upper()
    reason = d.get("reason") or ""
    if d.get("accepted"):
        return f"{co_id} is APPROVED and the request matches its full scope"
    r = d.get("refusal")
    if r == "no_change_order":
        return "No change order referenced"
    if r == "unknown_co":
        return f"{co_id} is not in the QMS register"
    if r == "co_not_approved":
        m = re.match(r"\S+ is (.+?) [-—] only an APPROVED", reason)
        return f"{co_id} is {m.group(1) if m else 'not approved'}, not APPROVED"
    if r == "no_recipe":
        return f"{co_id} has no implementation recipe in this prototype"
    if r == "scope_mismatch":
        return f"Outside the scope approved in {co_id}"
    return "Not understood as a supported label change"


def _decision_view(d: dict, cos: dict[str, dict], total: int) -> dict:
    p = d.get("parsed") or {}
    imp = d.get("impact") or None
    cr = d.get("change_request") or None
    reason = d.get("reason") or ""
    sug = re.search(r"e\.g\. '([^']+)'", reason)
    co_id = str(p.get("change_order") or "").upper() or None
    suggestion = sug.group(1) if sug else None
    if not suggestion and d.get("refusal") == "scope_mismatch" and co_id in CANONICAL:
        suggestion = CANONICAL[co_id]      # the wording that matches the approved scope exactly
    gate = _gate(d, cos)
    view = {
        "id": Path(str(d.get("file") or "")).stem, "ts": d.get("ts"), "prompt": d.get("prompt") or "",
        "accepted": bool(d.get("accepted")), "refusal": d.get("refusal"), "reason": reason,
        "headline": _headline(d), "suggestion": suggestion,
        "parsed": p, "intent_label": INTENT_LABEL.get(p.get("intent"), p.get("intent")),
        "spans": _spans(d.get("prompt") or "", p), "gate": gate, "scope_check": _scope_check(d, cos, gate),
        "change_order": co_id, "change_order_known": bool(co_id and co_id in cos),
        "change_request": None if not cr else {k: cr.get(k) for k in ("change_id", "change_order", "type", "title")},
        "change_page": CHANGE_PAGE.get((cr or {}).get("change_id")) if cr else None,
        "provenance": core.provenance(d.get("llm")), "machine_s": d.get("machine_s"),
        "impact": None, "implemented": None}
    if imp:
        view["impact"] = {
            "variant_count": imp.get("variant_count"), "total_variants": total, "by_market": imp.get("by_market") or {},
            "by_pack_level": imp.get("by_pack_level") or {}, "artwork_change": imp.get("artwork_change"),
            "variable_data_only": imp.get("variable_data_only"), "udi_di_change": imp.get("udi_di_change"),
            "graph_query": imp.get("graph_query"), "element_count": imp.get("element_count"),
            "element_types": imp.get("element_types") or {}, "languages": imp.get("languages") or [],
            "actions": imp.get("actions") or [], "stock": imp.get("stock") or {}}
    if d.get("change_record") or d.get("outcome"):
        view["implemented"] = {"outcome": d.get("outcome"), "timing_s": d.get("timing_s"),
                               "record_id": (d.get("change_record") or {}).get("record_id")}
    return view


@functools.lru_cache(maxsize=256)
def _read_decision(path: str, sig: str) -> dict:
    return C.read_json(path)


def _decision_files() -> list[Path]:
    return sorted(prompt.OUT_DIR.glob("prompt_*.json"), reverse=True) if prompt.OUT_DIR.exists() else []


def _decisions(limit: int | None = 20) -> list[dict]:
    out = []
    for f in _decision_files()[:limit] if limit else _decision_files():
        try:
            d = dict(_read_decision(str(f), core.file_sig(f)))
        except (OSError, ValueError):
            continue                     # a file being written right now
        d["file"] = f.name
        out.append(d)
    return out


def _decision_path(decision_id: str) -> Path:
    if not DECISION_ID.match(decision_id or ""):
        raise HTTPException(404, f"unknown decision {decision_id!r}")
    p = prompt.OUT_DIR / f"{decision_id}.json"
    if not p.exists():
        raise HTTPException(404, f"unknown decision {decision_id!r}")
    return p


# ----------------------------------------------------------------------------- change C2 (CO-0002)
def _signatures(recs: tuple[dict, ...], match) -> list[dict]:
    out = []
    for r in recs:
        if r.get("event") != "approved" or not match(r.get("payload") or {}):
            continue
        sig = (r.get("actor") or {}).get("signature") or {}
        out.append({"seq": r.get("seq"), "ts": r.get("ts"), "signed_by": sig.get("signed_by"), "role": sig.get("role"),
                    "meaning": sig.get("meaning"), "method": sig.get("method"), "hash": r.get("hash"),
                    "object": (r.get("payload") or {}).get("object")})
    return out


@functools.lru_cache(maxsize=4)
def _c2_result(sig: str) -> dict | None:
    rec = state.changes().get("C2")
    if not rec:
        return None
    r = rec.get("result") or {}
    proofs = changes.CHANGES_OUT / "C2" / "proofs"
    rows = []
    for row in r.get("rows") or []:
        vid, lot = row["variant_id"], row["lot"]
        _sku, mk, pk = C.split_variant(vid)
        d = proofs / vid
        red = row.get("redline") or {}
        rows.append({
            "variant_id": vid, "short": vid.replace("MTC-PB-", ""), "market": mk, "pack": pk,
            "label_version": row.get("label_version"), "lot": lot, "mfg_date": row.get("mfg_date"),
            "expiry_before": row.get("expiry_before"), "expiry_after": row.get("expiry_after"),
            "verdict_after": row.get("verdict_after"), "stale_proof_verdict": row.get("stale_proof_verdict"),
            "stale_proof_failed": row.get("stale_proof_failed") or [],
            "static_content_unchanged": row.get("static_content_unchanged"),
            "pre_effectivity_lot_unchanged": row.get("pre_effectivity_lot_unchanged"),
            "report_sha256": row.get("report_after_sha256"),
            "before_url": core.file_url(d / f"{lot}_before.png", 1400),
            "after_url": core.file_url(d / f"{lot}_after.png", 1400),
            "after_full": core.file_url(d / f"{lot}_after.png"),
            "verify_url": core.file_url(d / f"{lot}_after_verify.png"),
            "redline_url": core.file_url(red.get("png"), 1600) if red.get("png") else None,
            "redline_full": core.file_url(red.get("png")) if red.get("png") else None,
            "changes": red.get("items") or [], "change_count": red.get("changes")})
    lcr_path = prompt.OUT_DIR / "LCR-C2.json"
    return {
        "status": rec.get("status"), "source": rec.get("source"), "title": rec.get("title"),
        "change_order": rec.get("change_order"), "timing_s": rec.get("timing_s") or {},
        "provenance": core.provenance(rec.get("llm")),
        "stats": {k: r.get(k) for k in ("artwork_versions_created", "proofs", "static_content_unchanged",
                                        "pre_effectivity_lots_unchanged", "verdicts_after",
                                        "stale_36_month_proofs_blocked", "planned_batches_after_effectivity",
                                        "per_variant_s")},
        "outcome": r.get("outcome"), "rows": rows,
        "lcr": C.read_json(lcr_path) if lcr_path.exists() else None}


def _c2_view(sig: str, cos: dict[str, dict], decisions: list[dict], chg: dict[str, dict]) -> dict:
    rec = chg.get("C2")
    co = cos.get("CO-0002", {})
    sc = co.get("scope", {})
    accepted = [d for d in decisions if d.get("accepted") and (d.get("change_request") or {}).get("change_id") == "C2"]
    implemented_by = next((d for d in decisions if (d.get("change_request") or {}).get("change_id") == "C2"
                           and (d.get("change_record") or d.get("outcome"))), None)
    released = str((rec or {}).get("status", "")).startswith("approved")
    status = "released" if released else "implemented" if rec else "ready" if accepted else "locked"
    recs = core.ledger_records(sig)
    rel = next((r for r in reversed(recs) if r.get("event") == "released"
                and (r.get("payload") or {}).get("change_id") == "C2"), None)
    return {
        "status": status,
        "change_order": {"id": "CO-0002", "title": co.get("title"), "status": co.get("status"),
                         "field": sc.get("field"), "from": sc.get("from"), "to": sc.get("to"),
                         "effective_from": (co.get("effectivity") or {}).get("from"),
                         "effectivity_note": (co.get("effectivity") or {}).get("note")},
        "candidate": Path(accepted[0]["file"]).stem if accepted else None,
        "implemented_by": Path(implemented_by["file"]).stem if implemented_by else None,
        "expected_s": C2_EXPECTED_S,
        "result": _c2_result(sig) if rec else None,
        "signatures": _signatures(recs, lambda p: p.get("change_id") == "C2") if rec else [],
        "released": None if not rel else {"seq": rel.get("seq"), "ts": rel.get("ts"), "hash": rel.get("hash"),
                                          "note": (rel.get("payload") or {}).get("note")}}


# ----------------------------------------------------------------------------- GenAI phrase drafts
def _previews(recs: tuple[dict, ...]) -> dict[str, dict[str, dict]]:
    """Latest preview per (phrase, variant), rebuilt from the Design agent's ledger records (compile / rejected)."""
    out: dict[str, dict[str, dict]] = {}
    for r in recs:
        p = r.get("payload") or {}
        if r.get("event") == "compile" and str(p.get("reason", "")).startswith("preview of authored phrase "):
            pid = str(p["reason"]).split("preview of authored phrase ", 1)[1].strip()
            vid = str(p.get("variant_id"))
            base = authoring.OUT_DIR / f"{pid}_{vid}_preview"
            out.setdefault(pid, {})[vid] = {
                "variant_id": vid, "compiled": True, "verdict": p.get("verdict"), "blocked_by": None, "reason": None,
                "layout_scale": p.get("layout_scale"), "ts": r.get("ts"), "seq": r.get("seq"), "hash": r.get("hash"),
                "png_url": core.file_url(base.with_suffix(".png"), 1400), "png_full": core.file_url(base.with_suffix(".png")),
                "verify_url": core.file_url(Path(str(base) + "_verify.png"))}
        elif r.get("event") == "rejected" and str(p.get("object", "")).startswith("preview compile "):
            m = re.match(r"preview compile (\S+) with (\S+)$", str(p["object"]))
            if not m:
                continue
            vid, pid = m.groups()
            reason = str(p.get("reason") or "")
            out.setdefault(pid, {})[vid] = {
                "variant_id": vid, "compiled": False, "verdict": None,
                "blocked_by": "layout" if reason.startswith("does not fit") else "approval", "reason": reason,
                "layout_scale": None, "ts": r.get("ts"), "seq": r.get("seq"), "hash": r.get("hash"),
                "png_url": None, "png_full": None, "verify_url": None}
    return out


def _draft_view(pid: str, ph: dict, recs: tuple[dict, ...], previews: dict[str, dict[str, dict]]) -> dict:
    st = ph.get("status") or {}
    sha = ph.get("approved_sha256") or {}
    langs = []
    for lg in ("en", *authoring.LANGS):
        s = str(st.get(lg, ""))
        langs.append({"lang": lg, "name": LANG_NAMES.get(lg, lg), "text": (ph.get("text") or {}).get(lg),
                      "status": s, "approved": s == "approved", "sha256": sha.get(lg),
                      "signer_role": "Regulatory Affairs" if lg == "en" else "Linguist"})
    drafted = next((r for r in reversed(recs) if r.get("event") == "phrase_drafted"
                    and (r.get("payload") or {}).get("phrase_id") == pid), None)
    n_ok = sum(1 for x in langs if x["approved"])
    pv = previews.get(pid, {})
    return {
        "phrase_id": pid, "title": ph.get("title"), "version": ph.get("version"), "hazard": ph.get("hazard"),
        "request": ph.get("request"), "category": ph.get("category"), "origin": ph.get("origin"),
        "rationale": ph.get("rationale"), "draft_rule_errors": ph.get("draft_rule_errors") or [],
        "provenance": core.provenance(ph.get("llm")), "languages": langs, "approved_count": n_ok,
        "total": len(langs), "source_approved": bool(langs[0]["approved"]), "fully_approved": n_ok == len(langs),
        "drafted_at": drafted.get("ts") if drafted else None,
        "drafted_hash": drafted.get("hash") if drafted else None,
        "signatures": _signatures(recs, lambda p: str(p.get("object", "")).startswith(f"phrase {pid} [")),
        "previews": [pv[x["variant_id"]] for x in PREVIEWS if x["variant_id"] in pv]}


def _drafts_view() -> list[dict]:
    sig = core.state_sig()
    recs = core.ledger_records(sig)
    previews = _previews(recs)
    phrases = state.read_yaml("phrase_drafts.yaml", {"phrases": {}}).get("phrases") or {}
    return [_draft_view(pid, ph, recs, previews) for pid, ph in reversed(list(phrases.items()))]


def _draft_or_404(pid: str) -> dict:
    phrases = state.read_yaml("phrase_drafts.yaml", {"phrases": {}}).get("phrases") or {}
    if pid not in phrases:
        raise HTTPException(404, f"{pid} is not a drafted phrase")
    return phrases[pid]


def _one_draft(pid: str) -> dict:
    return next(d for d in _drafts_view() if d["phrase_id"] == pid)


# ============================================================================= routes: change request
@router.get("/overview")
def overview() -> dict:
    """Examples, the QMS change-order register (runtime status), the decision log and the state of change C2."""
    sig = core.state_sig()
    cos = state.change_orders()
    chg = state.changes()
    total = len(core.portfolio(sig))
    every = _decisions(None)
    stops = {k: 0 for k in ("intent", "co_ref", "register", "approved", "recipe", "scope", "accepted")}
    for d in every:                      # where the QMS gate stopped each request (accepted = passed every step)
        k = _failed_step(d) or "accepted"
        stops[k] = stops.get(k, 0) + 1
    return {"examples": EXAMPLES, "register": _register(cos, chg),
            "decisions": [_decision_view(d, cos, total) for d in every[:20]],
            "decision_count": len(every), "stops": stops,
            "c2": _c2_view(sig, cos, every, chg), "total_variants": total,
            "synthetic_notice": C.SYNTHETIC_NOTICE}


@router.get("/decisions/{decision_id}")
def decision_record(decision_id: str) -> dict:
    """The stored decision record (JSON) as the engine wrote it."""
    return C.read_json(_decision_path(decision_id))


def _reader(provider: str) -> str:
    """The model a language job runs on, for job titles: the selected Gemini model (cloud), Gemma 4 (local) or the
    rules engine - named so the Studio's job chip can split the model off the task (model/meta.ts jobLabelParts)."""
    if provider == "gemini":
        return f"{llm.gemini_display_name(llm.selected_gemini_model())} (cloud)"      # as Reg-Watch names it
    return {"ollama": "Gemma 4 (local)", "rules": "rules engine"}.get(provider, provider)


@router.post("/interpret")
def interpret(body: InterpretBody) -> dict:
    """Prompt -> Author agent (LLM or rules, schema + grounding checks) -> rules decision against the QMS register.
    Runs as a job; the result is the decision view."""
    text = _clean_text(body.text, "request", 600)
    provider = core.resolve_provider(body.provider)

    def run() -> dict:
        res = _interpret(text, provider)
        cos = state.change_orders()
        return _decision_view({**res, "file": Path(str(res.get("file"))).name}, cos,
                              len(core.portfolio(core.state_sig())))

    return jobs.start_call("prompt-interpret", f"Author agent reads the request · {_reader(provider)}", run)


@router.post("/implement")
def implement(body: ImplementBody) -> dict:
    """Implement change C2 from an ACCEPTED decision for CO-0002 (child process, like the Streamlit cockpit):
    print proofs before/after per variant, blind verification, redlines, draft label-change record."""
    if body.decision_id:
        path = _decision_path(body.decision_id)
    else:
        acc = [d for d in _decisions(None) if d.get("accepted")
               and (d.get("change_request") or {}).get("change_id") == "C2"]
        if not acc:
            raise _refused("no accepted request for CO-0002 yet - interpret one first")
        path = prompt.OUT_DIR / acc[0]["file"]
    d = C.read_json(path)
    if not d.get("accepted") or (d.get("change_request") or {}).get("change_id") != "C2":
        raise _refused("only an ACCEPTED request for CO-0002 (change C2) can be implemented here")
    if "C2" in state.changes():
        raise _refused("C2 is already implemented (reset the demo to start again)")
    co = state.change_orders().get("CO-0002", {})
    sc = co.get("scope", {})
    label = f"Implement C2 · CO-0002 shelf life {sc.get('from')} → {sc.get('to')} months"
    return jobs.start_cli("implement-prompt", _project_path(path), label=label, timeout=900)


@router.post("/release")
def release() -> dict:
    """Approve & release C2: simulated RA + QA e-signatures bound to the verify reports of the new print proofs."""
    try:
        rec = jobs.run_now(lambda: changes.approve_change("C2"))
    except changes.ChangeRefused as exc:
        raise _refused(str(exc)) from None
    sig = core.state_sig()
    return {"ok": True, "status": rec.get("status"),
            "signatures": _signatures(core.ledger_records(sig), lambda p: p.get("change_id") == "C2")}


# ============================================================================= routes: GenAI phrase drafting
@router.get("/drafts")
def drafts() -> dict:
    """GenAI-drafted phrases (newest first) with per-language approval status and the latest previews."""
    return {"drafts": _drafts_view(), "previews": PREVIEWS, "default_request": DEFAULT_REQUEST,
            "languages": [{"lang": lg, "name": LANG_NAMES[lg]} for lg in ("en", *authoring.LANGS)]}


@router.post("/draft")
def draft(body: DraftBody) -> dict:
    """Author agent drafts a new warning (EN + 5 languages); stored as PENDING with its provenance. Runs as a job."""
    req = _clean_text(body.request, "request", 400)
    provider = core.resolve_provider(body.provider)

    def run() -> dict:
        res = authoring.draft(req, provider=provider)
        return {**_one_draft(res["phrase_id"]), "machine_s": res.get("machine_s")}

    return jobs.start_call("phrase-draft", f"Author agent drafts the warning · {_reader(provider)}", run)


@router.post("/drafts/{pid}/approve")
def approve(pid: str, body: ApproveBody) -> dict:
    """Simulated e-signature: RA on the English source, or a linguist on one translation (Translation QA first)."""
    ph = _draft_or_404(pid)
    lang = body.lang.lower()
    if lang not in ("en", *authoring.LANGS):
        raise HTTPException(422, f"unknown language {body.lang!r}")
    if (ph.get("status") or {}).get(lang) == "approved":
        raise _refused(f"{pid} [{lang}] is already approved")

    def sign() -> None:
        if lang == "en":
            authoring.approve_source(pid)
        else:
            authoring.approve_translation(pid, lang)

    try:
        jobs.run_now(sign)
    except PermissionError as exc:
        raise _refused(str(exc)) from None
    return _one_draft(pid)


@router.post("/drafts/{pid}/preview")
def preview(pid: str, body: PreviewBody) -> dict:
    """Design agent compiles a box label with the drafted warning (refused while a needed language is not approved,
    or when it does not fit the template); compiled previews are verified blind. Runs as a job."""
    _draft_or_404(pid)
    item = next((x for x in PREVIEWS if x["variant_id"] == body.variant), None)
    if item is None:
        raise HTTPException(422, f"preview variants: {', '.join(x['variant_id'] for x in PREVIEWS)}")

    def run() -> dict:
        res = authoring.preview(pid, item["variant_id"])
        recs = core.ledger_records(core.state_sig())
        view = _previews(recs).get(pid, {}).get(item["variant_id"], {})
        return {**view, **{k: res.get(k) for k in ("compiled", "variant_id", "blocked_by", "reason", "verdict")},
                "min_font_pt": res.get("min_font_pt"), "failed": res.get("failed") or [], "phrase_id": pid,
                "label": item["label"]}

    return jobs.start_call("phrase-preview", f"Design agent · {item['label']} preview with {pid}", run)
