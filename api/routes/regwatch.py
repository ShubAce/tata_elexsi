"""Reg-Watch & Impact for LabelTwin Studio (/reg-watch).

notice -> validated rule delta (LLM or deterministic rules, with provenance) -> impact (knowledge-graph traversal
over the 45 compiled labels) -> three human gates: RA e-signs CO-0001 -> recompile + blind verify (change C1) ->
RA + QA e-sign and release -> result, machine time, redline evidence and the audit trail of the change.

The same engine calls as ``screens/3_regwatch_impact.py``; every write goes through :mod:`api.jobs` (one writer at a
time, 409 while another job writes). Reads are cached on the state signature (ledger + runtime state files) plus the
signatures of the delta files, so an action shows up on the next request.
"""
from __future__ import annotations

import functools
import io
import math
import re
import threading
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from labeltwin import changes, impact, llm, regwatch, state
from labeltwin import config as C

from .. import core, jobs

router = APIRouter(prefix="/api/reg-watch", tags=["reg-watch"])

CHANGE_ID, CO_ID, C1_NOTICE = "C1", "CO-0001", "RW-001"
MARKETS = ("US", "EU", "JP")
PACKS = ("UNIT", "BOX", "SHIPPER")
# Typical wall time (s) of the notice analysis per provider, measured 7 Dec 2026 (Gemini 3.5 Flash-Lite ~4 s while its
# model check answered in ~1.4 s; local gemma4:12b ~27 s; the rules ~1 s). The SAME rule as the Studio's progress bars:
# web/components/model/meta.ts expectedSeconds(provider, "notice", state) - keep the two in step.
ANALYSE_S = {"ollama": 27.0, "gemini": 4.0, "rules": 1.0}
GEMINI_REF_LATENCY_S = 1.4                      # the check latency the Gemini figure was measured with
RATIO_MIN, RATIO_MAX = 0.7, 1.5                 # one check is a single noisy sample: -30 % ... +50 %, no more
FAILS_AT_ONCE = {"quota", "auth", "retired", "bad_request", "network"}    # Google refuses at once
ANSWERS_UNUSABLE = {"wrong", "blocked", "incomplete"}                    # it answers, the rules answer after it


def _round1(s: float) -> float:
    """One decimal, halves up (JavaScript Math.round(s * 10) / 10, as meta.ts rounds)."""
    return math.floor(s * 10 + 0.5) / 10


def _analyse_s() -> dict:
    """Expected analysis time per provider. Gemini's scales with the selected model's model-CHECK latency (``latency_s``
    of its row; never with a later real task's), clamped to 0.7-1.5 x. A selected model that failed: Google refuses at
    once (quota, key, retired, bad request, network) -> 2 s + the rules; it answers but unusably (schema, safety, cut
    off) -> its time + the rules; anything else (time-out, server error, rate limit, unknown) -> the Gemini time-out
    + the rules. No key -> the rules. Ollama not running -> 1 s + the rules."""
    rules = ANALYSE_S["rules"]
    est = dict(ANALYSE_S)
    if core.ollama_status().get("up") is False:
        est["ollama"] = _round1(1 + rules)
    st = llm.gemini_status()
    if not st.get("configured"):
        est["gemini"] = rules
        return est
    row = next((r for r in st.get("models") or [] if r.get("id") == st.get("model")), None)
    lat = (row or {}).get("latency_s")
    ratio = min(RATIO_MAX, max(RATIO_MIN, float(lat) / GEMINI_REF_LATENCY_S)) if lat else 1.0
    gemini = ANALYSE_S["gemini"] * ratio
    if row is not None:
        failed = None if row.get("ok") else (row.get("kind") or "unknown")
    elif st.get("probe_error"):       # "auth: the API key was rejected (...)"
        m = re.match(r"^([a-z_]+):", str(st["probe_error"]))
        failed = m.group(1) if m else "unknown"
    else:
        failed = None
    if not failed:
        est["gemini"] = _round1(gemini)
    elif failed in FAILS_AT_ONCE:
        est["gemini"] = _round1(2 + rules)
    elif failed in ANSWERS_UNUSABLE:
        est["gemini"] = _round1(gemini + rules)
    else:
        est["gemini"] = _round1(llm.GEMINI_TIMEOUT_S + rules)
    return est

SIGNERS_CO = [{"name": "RA reviewer (simulated)", "role": "Regulatory Affairs", "meaning": "Approved — regulatory delta"}]
SIGNERS_RELEASE = [{"name": "RA reviewer (simulated)", "role": "Regulatory Affairs", "meaning": "Approved — regulatory content"},
                   {"name": "QA reviewer (simulated)", "role": "Quality Assurance", "meaning": "Approved for release"}]


class AnalyseBody(BaseModel):
    provider: str | None = None


class ApproveBody(BaseModel):
    notice_id: str = C1_NOTICE


# ----------------------------------------------------------------------------- helpers
def _refuse(message: str) -> HTTPException:
    """A refused gate: 409 with a readable message (the browser shows it as is)."""
    return HTTPException(409, {"refused": True, "message": message})


def _fix(v: Any) -> Any:
    """Undo cp1252 mojibake in PDF text-layer strings ('Â·' -> '·', 'Ã˜' -> 'Ø'); anything else unchanged."""
    if isinstance(v, str) and any(m in v for m in ("Â", "Ã", "â€")):
        try:
            return v.encode("cp1252").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return v.replace("Â·", "·")
    return v


@functools.lru_cache(maxsize=64)
def _read_json(path: str, sig: str) -> Any:
    return C.read_json(path)


def _json_or_none(p: Path) -> Any:
    try:
        return _read_json(str(p), core.file_sig(p)) if p.exists() else None
    except (OSError, ValueError):
        return None


@functools.lru_cache(maxsize=256)
def _png_size(path: str, mtime_ns: int) -> tuple[int, int]:
    from PIL import Image
    with Image.open(path) as im:
        return im.size


def _size(p: Path | None) -> tuple[int, int] | None:
    try:
        return _png_size(str(p), p.stat().st_mtime_ns) if p else None
    except OSError:
        return None


def _delta_path(nid: str) -> Path:
    return regwatch.OUT_DIR / f"{nid}_delta.json"


def _delta_raw(nid: str) -> dict | None:
    return _json_or_none(_delta_path(nid))


def _deltas_sig() -> str:
    d = regwatch.OUT_DIR
    return "|".join(core.file_sig(p) for p in sorted(d.glob("*_delta.json"))) if d.exists() else ""


def _notice_or_404(nid: str) -> dict:
    try:
        return regwatch.get_notice(nid)
    except KeyError:
        raise HTTPException(404, f"unknown notice {nid}") from None


def _brief(rec: dict | None) -> dict | None:
    if not rec:
        return None
    return {"seq": rec.get("seq"), "ts": rec.get("ts"), "hash": rec.get("hash"), "event": rec.get("event")}


def _last(sig: str, pred) -> dict | None:
    out = None
    for r in core.ledger_records(sig):
        if pred(r):
            out = r
    return out


def _analysis_records(sig: str) -> dict[str, dict]:
    """Last 'regwatch' ledger record per notice (when and by which provider it was analysed)."""
    out: dict[str, dict] = {}
    for r in core.ledger_records(sig):
        if r.get("event") == "regwatch":
            nid = (r.get("payload") or {}).get("notice_id")
            if nid:
                out[nid] = r
    return out


def _glyph_ref(text: str | None) -> dict | None:
    """Glyph text of a delta ('EC REP') -> engine glyph id + URL of its rendering (None if not in the library)."""
    if not text:
        return None
    from labeltwin import symbols
    gid = str(text).strip().lower().replace(" ", "_")
    return {"text": text, "gid": gid if gid in symbols.GLYPHS else None,
            "url": f"/api/reg-watch/glyph/{gid}" if gid in symbols.GLYPHS else None}


# ----------------------------------------------------------------------------- notices + deltas
def _notice_meta(n: dict) -> dict:
    title = n.get("title") or n["file"][len(n["id"]) + 1:-3].replace("_", " ")
    headline, _, subject = title.partition(" - ")
    return {"id": n["id"], "title": title, "headline": headline.strip(), "subject": subject.strip() or None,
            "source": n.get("source"), "instrument": n.get("instrument"), "published": str(n.get("published") or ""),
            "note": n.get("note"), "file": n.get("file"), "sha256": n.get("sha256")}


def _outcome(res: dict) -> tuple[str, str]:
    """What the delta leads to (as the Streamlit page explains it): change / adopted / rule_update / no_impact."""
    d, target, rc = res.get("delta") or {}, res.get("target"), res.get("rule_check")
    if target and not target.get("already_active"):
        return "change", ("The new symbol-pack version is resolved from the versioned symbol library "
                          f"({target.get('from_pack')} → {target.get('to_pack')}) — never taken from the language model.")
    if target:
        return "adopted", f"{target.get('to_pack')} is already active for {target.get('market')} — nothing left to change."
    if rc and not rc.get("consistent"):
        return "rule_update", "Rule-pack update proposed for RA review: " + str(rc.get("summary"))
    note = "No label-content impact: the delta is recorded in the audit ledger and no change request is created."
    if d.get("change_type") == "process_requirement":
        note += (" The inspection it asks for maps to the existing Verify reports and e-signatures (inspection "
                 "records).")
    if rc:
        note += " The corrected date is checked against the rule packs that cite the decision."
    return "no_impact", note


def _delta_view(nid: str, sig: str) -> dict | None:
    res = _delta_raw(nid)
    if not res:
        return None
    d = dict(res.get("delta") or {})
    d["summary"] = _fix(d.get("summary"))
    g = d.get("glyph_change")
    outcome, note = _outcome(res)
    return {"notice_id": nid, "delta": d, "provenance": core.provenance(res.get("llm")),
            "rule_errors": res.get("rule_errors") or [], "target": res.get("target"), "rule_check": res.get("rule_check"),
            "proposal": res.get("proposal"), "machine_s": res.get("machine_s"), "approved": res.get("approved"),
            "glyphs": {"from": _glyph_ref(g.get("from")), "to": _glyph_ref(g.get("to"))} if g else None,
            "outcome": outcome, "outcome_note": note, "record": _brief(_analysis_records(sig).get(nid))}


@router.get("/notices")
def list_notices() -> dict:
    """The regulatory notices in the Reg-Watch inbox and whether each has been analysed (with the ledger record)."""
    sig = core.state_sig()
    recs = _analysis_records(sig)
    out = []
    for n in regwatch.list_notices():
        res = _delta_raw(n["id"])
        d = (res or {}).get("delta") or {}
        out.append({**_notice_meta(n), "analysed": bool(res), "change_type": d.get("change_type"),
                    "label_content_impact": d.get("label_content_impact"),
                    "outcome": _outcome(res)[0] if res else None,
                    "provider": ((res or {}).get("llm") or {}).get("provider"),
                    "record": _brief(recs.get(n["id"]))})
    return {"notices": out, "default": C1_NOTICE if any(n["id"] == C1_NOTICE for n in out) else (out[0]["id"] if out else None),
            "change_notice": C1_NOTICE}


@router.get("/notices/{nid}")
def notice_detail(nid: str) -> dict:
    """One notice (full paraphrased text) and its validated rule delta, if it has been analysed."""
    n = _notice_or_404(nid)
    sig = core.state_sig()
    return {"notice": {**_notice_meta(n), "body": n.get("body", "")}, "delta": _delta_view(nid, sig),
            "is_change_notice": nid == C1_NOTICE, "estimates": {"analyse_s": _analyse_s()}}


@router.post("/notices/{nid}/analyse")
def analyse_notice(nid: str, body: AnalyseBody | None = None) -> dict:
    """Reg-Watch agent: the language model (or the rules) turns the notice into a schema-validated, rule-checked delta.
    Background job (gemma4 via Ollama ~27 s, rules near-instant); poll /api/jobs/{id}."""
    _notice_or_404(nid)
    signed = (_delta_raw(nid) or {}).get("approved")
    if signed:
        # the e-signed delta is the basis of the change order: a new analysis would overwrite it and void the signature
        raise _refuse(f"the {nid} delta is e-signed by {signed.get('by') or 'RA'}"
                      + (f" ({signed['change_order']})" if signed.get("change_order") else "")
                      + " — a new analysis would void the signature")
    prov = core.resolve_provider(body.provider if body else None)

    def run() -> dict:
        res = regwatch.process(nid, provider=prov)
        return {"notice_id": nid, "requested": prov, "change_type": res["delta"]["change_type"],
                "label_content_impact": res["delta"]["label_content_impact"], "has_target": bool(res.get("target")),
                "proposal": res.get("proposal"), "machine_s": res.get("machine_s"),
                "provenance": core.provenance(res.get("llm"))}

    who = (f"{llm.gemini_display_name(llm.selected_gemini_model())} (cloud)" if prov == "gemini"
           else f"{core.local_model_name(llm.OLLAMA_MODEL)} (local)" if prov == "ollama"   # 'Gemma 4 12B (local)'
           else core.PROVIDER_LABELS.get(prov, prov))
    label = f"Reg-Watch agent reads {nid} · {who}"
    return jobs.start_call("regwatch-analyse", label, run, mutating=True)


# ----------------------------------------------------------------------------- the change (C1)
def _co_view(co: dict) -> dict:
    return {"id": CO_ID, "title": co.get("title"), "status": co.get("status"), "type": co.get("type"),
            "origin": co.get("origin"), "scope": co.get("scope"), "effectivity": co.get("effectivity"),
            "disposition": co.get("disposition_of_existing_stock"), "approved_by": co.get("approved_by"),
            "approved_at_utc": co.get("approved_at_utc"), "approval_sha256": co.get("approval_sha256"),
            "approval_problem": co.get("approval_problem")}


def _signature_view(rec: dict) -> dict:
    a = rec.get("actor") or {}
    s = a.get("signature") or {}
    p = rec.get("payload") or {}
    return {"seq": rec.get("seq"), "ts": rec.get("ts"), "event": rec.get("event"), "hash": rec.get("hash"),
            "prev_hash": rec.get("prev_hash"), "signed_by": s.get("signed_by") or a.get("id"),
            "role": s.get("role") or a.get("role"), "meaning": s.get("meaning"), "method": s.get("method"),
            "signed_at": s.get("signed_at") or rec.get("ts"), "object": p.get("object"),
            "change_order": p.get("change_order"), "approval_sha256": p.get("approval_sha256"),
            "artifact_kind": p.get("artifact_kind"), "variants": len(p.get("variants") or []), "note": p.get("note")}


def _facts(sig: str) -> dict:
    co = state.change_orders().get(CO_ID, {})
    c1 = state.changes().get(CHANGE_ID)
    res = _delta_raw(C1_NOTICE)
    implemented = bool(c1)
    released = bool(c1 and str(c1.get("status", "")).startswith("approved"))
    co_ok = co.get("status") == "APPROVED"
    delta_ok = bool(res and res.get("approved"))
    analysed = bool(res) or implemented
    has_target = bool(res and res.get("target")) or implemented or (co_ok and delta_ok)
    approved = implemented or (co_ok and delta_ok)
    stage = ("released" if released else "release" if implemented else "implement" if approved else
             "approve" if has_target else "no_impact" if analysed else "analyse")
    t_an = _analysis_records(sig).get(C1_NOTICE)
    t_co = _last(sig, lambda r: r.get("event") == "approved"
                 and (r.get("payload") or {}).get("object") == f"regulatory delta {C1_NOTICE}")
    t_im = _last(sig, lambda r: r.get("event") == "change_implemented" and (r.get("payload") or {}).get("change_id") == CHANGE_ID)
    t_rel = _last(sig, lambda r: r.get("event") == "released" and (r.get("payload") or {}).get("change_id") == CHANGE_ID)
    return {"analysed": analysed, "has_target": has_target, "co_status": co.get("status"), "co_approved": co_ok,
            "delta_approved": delta_ok, "approved": approved, "implemented": implemented, "released": released,
            "stage": stage, "already_active": bool(res and (res.get("target") or {}).get("already_active")),
            "at": {"analysed": _brief(t_an), "approved": _brief(t_co), "implemented": _brief(t_im), "released": _brief(t_rel)}}


def _skus(sig: str) -> list[dict]:
    out, seen = [], set()
    for r in sorted(core.portfolio(sig), key=lambda r: r["sku"]):
        if r["sku"] in seen:
            continue
        seen.add(r["sku"])
        dia, _, length = str(r.get("size") or "").partition(" x ")
        out.append({"sku": r["sku"], "ref": r.get("ref"), "label": f"Ø {dia} × {length}" if length else r["sku"]})
    return out


def _cells(sig: str) -> list[dict]:
    """The 45 labels for the impact map: latest version, verdict, thumbnail and physical size."""
    out = []
    for r in core.portfolio(sig):
        vid, ver = r["variant_id"], r.get("latest")
        png = C.label_dir(vid) / f"{ver}.png" if ver else None
        sz = _size(png)
        b = core.bom(vid, sig) if ver else None
        dpi = (((b or {}).get("versions") or {}).get(ver, {}).get("artifacts") or {}).get("png_dpi") or 300
        out.append({"variant_id": vid, "sku": r["sku"], "market": r["market"], "pack": r["pack"],
                    "version": ver, "versions": r.get("versions") or [], "verdict": r.get("verdict"),
                    "verdict_note": r.get("verdict_note"), "risk": r.get("risk"), "symbol_pack": r.get("symbol_pack"),
                    "part_no": r.get("part_no"), "thumb": core.file_url(png, 240) if png else None,
                    "preview": core.file_url(png, 1400) if png else None,
                    "px": list(sz) if sz else None,
                    "mm": [round(sz[0] / dpi * 25.4, 1), round(sz[1] / dpi * 25.4, 1)] if sz else None})
    return out


def _hits(variants: list[str], symbol: str, sig: str) -> dict[str, dict]:
    """Where the affected element sits on each label (Label-BOM slot box, as fractions of the artwork)."""
    out: dict[str, dict] = {}
    for vid in variants:
        b = core.bom(vid, sig)
        if not b:
            continue
        ver = b["latest"]
        v = b["versions"][ver]
        dpi = (v.get("artifacts") or {}).get("png_dpi") or 300
        sz = _size(C.label_dir(vid) / f"{ver}.png")
        if not sz:
            continue
        wmm, hmm = sz[0] / dpi * 25.4, sz[1] / dpi * 25.4
        for e in v.get("elements", []):
            s = e.get("symbol") or {}
            if s.get("ref") == symbol and e.get("slot_bbox_mm"):
                x0, y0, x1, y1 = e["slot_bbox_mm"]
                out[vid] = {"element": e.get("element_id"), "glyph": s.get("glyph"), "x": round(x0 / wmm, 4),
                            "y": round(y0 / hmm, 4), "w": round((x1 - x0) / wmm, 4), "h": round((y1 - y0) / hmm, 4)}
                break
    return out


def _impact_view(sig: str) -> dict:
    cr = changes.change_request_for(CHANGE_ID)
    imp = impact.assess(cr, G=core.kg(sig))
    rows = core.portfolio(sig)
    symbol = cr["detail"]["symbol"]
    return {"change_id": CHANGE_ID, "change_order": cr.get("change_order"), "title": cr.get("title"),
            "graph_query": imp["graph_query"], "machine_ms": imp["machine_ms"], "variants": imp["variants"],
            "variant_count": imp["variant_count"], "total": len(rows),
            "by_market": {m: imp["by_market"].get(m, 0) for m in MARKETS},
            "market_totals": {m: sum(1 for r in rows if r["market"] == m) for m in MARKETS},
            "by_pack_level": {p: imp["by_pack_level"].get(p, 0) for p in PACKS},
            "pack_totals": {p: sum(1 for r in rows if r["pack"] == p) for p in PACKS},
            "element_count": imp["element_count"], "element_types": imp["element_types"],
            "languages": imp["languages"], "artwork_change": imp["artwork_change"],
            "variable_data_only": imp["variable_data_only"], "udi_di_change": imp["udi_di_change"],
            "actions": imp["actions"], "stock": imp["stock"], "symbol": symbol, "market": cr["detail"].get("market"),
            "from_pack": cr["detail"].get("from_pack"), "to_pack": cr["detail"].get("to_pack"),
            "hits": _hits(imp["variants"], symbol, sig)}


def _pack_order(vid: str) -> tuple:
    sku, mk, pk = C.split_variant(vid)
    return sku, MARKETS.index(mk) if mk in MARKETS else 9, PACKS.index(pk) if pk in PACKS else 9


def _result_view(c1: dict) -> dict:
    r = c1.get("result") or {}
    t = c1.get("timing_s") or {}
    vers = r.get("versions") or {}
    rel = r.get("released_versions_reverified") or {}
    notes = sorted({e.get("verdict_note") for e in rel.get("examples", []) if e.get("verdict_note")})
    new_v = "/".join(sorted({v[1] for v in vers.values() if len(v) > 1})) or "new"
    old_v = "/".join(sorted({v[0] for v in vers.values() if v and v[0]})) or "released"
    # short labels (the card is narrow); the title says it in full
    parts = [("compile", f"Compile {new_v}", f"Design agent compiles the new {new_v} labels", t.get("compile", 0.0)),
             ("verify", f"Verify {new_v}", f"Verify agent checks each new {new_v} label blind", t.get("verify", 0.0)),
             ("reverify_released", f"Re-verify {old_v}",
              f"the released {old_v} labels re-checked under the new pack", t.get("reverify_released", 0.0)),
             ("redline", "Redlines", f"{old_v} → {new_v} redline per label", t.get("redline", 0.0))]
    other = round(max(0.0, (t.get("total") or 0.0) - sum(p[3] for p in parts)), 2)
    stock = (c1.get("impact") or {}).get("stock") or {}
    redlines = []
    for x in sorted(r.get("redlines") or [], key=lambda x: _pack_order(x["variant_id"])):
        vid = x["variant_id"]
        sku, mk, pk = C.split_variant(vid)
        before, after = (vers.get(vid) or [None, None])[:2]
        redlines.append({"variant_id": vid, "sku": sku, "market": mk, "pack": pk, "changes": x.get("changes"),
                         "kinds": x.get("kinds") or [],
                         "items": [{"kind": i.get("kind"), "before": _fix(i.get("before")), "after": _fix(i.get("after"))}
                                   for i in x.get("items") or []],
                         "before_version": before, "after_version": after,
                         "thumb": core.file_url(C.label_dir(vid) / f"{after}.png", 240) if after else None})
    n = (c1.get("impact") or {}).get("variant_count") or len(vers)
    return {"status": c1.get("status"), "released": str(c1.get("status", "")).startswith("approved"),
            "source": c1.get("source"), "change_order": c1.get("change_order"), "title": c1.get("title"),
            "compiled": r.get("compiled"), "new_versions": sorted({v[1] for v in vers.values() if len(v) > 1}),
            "verdicts": r.get("verdicts") or {}, "min_layout_scale": r.get("min_layout_scale"),
            "min_font_pt": r.get("min_font_pt"),
            "reverified": {"count": rel.get("count"), "verdicts": rel.get("verdicts") or {}, "notes": notes,
                           "version": old_v, "use_up_until": stock.get("use_up_until"),
                           "policy_only": bool(notes) and all(str(x).startswith("blocked by company policy only")
                                                              for x in notes)},
            "timing": [{"key": k, "label": lbl, "title": ttl, "s": round(float(s or 0), 2)} for k, lbl, ttl, s in parts]
                      + [{"key": "other", "label": "Impact + graph", "title": "impact traversal, state update and "
                          "knowledge-graph rebuild", "s": other}],
            "total_s": t.get("total"), "workers": changes._workers(n, None), "variants": n,
            "provenance": core.provenance(c1.get("llm")), "redlines": redlines}


def _audit(sig: str) -> list[dict]:
    """Ledger records of this change (as on the Streamlit page), runs of compile / verify folded into one row."""
    from cockpit import views

    from .audit import actor_text, summary   # display text: plain plurals, em dashes, the change order named
    recs = core.ledger_records(sig)

    def seqs(ev: str) -> list[int]:
        return [x["seq"] for x in recs if x.get("event") == ev and (x.get("payload") or {}).get("change_id") == CHANGE_ID]

    lo, hi = (seqs("change_proposed") or [0])[-1], (seqs("change_implemented") or [-1])[-1]
    keep = [x for x in recs if lo <= x["seq"] <= hi or (x.get("payload") or {}).get("change_id") == CHANGE_ID
            or (x.get("payload") or {}).get("change_order") == CO_ID
            or (x.get("event") == "regwatch" and (x.get("payload") or {}).get("notice_id") == C1_NOTICE)]
    out = []
    for g in views._runs(keep):
        r, last = g[0], g[-1]
        summ = summary(r) if len(g) == 1 else f"{len(g)} records · first: {summary(r)}"
        out.append({"seq": r["seq"], "seq_to": last["seq"], "count": len(g), "ts": r["ts"], "event": r["event"],
                    "actor": actor_text(r), "actor_type": (r.get("actor") or {}).get("type"),
                    "summary": _fix(summ), "hash": last.get("hash"), "prev_hash": r.get("prev_hash")})
    return out


def _showcase_runs() -> list[float]:
    """Machine time of change C1 in each measured showcase run (out/eval/showcase_runs.jsonl, one JSON per line)."""
    import json
    p = C.OUT / "eval" / "showcase_runs.jsonl"
    out: list[float] = []
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            v = json.loads(line).get(CHANGE_ID) if line.strip() else None
            if isinstance(v, (int, float)) and v > 0:
                out.append(float(v))
    except (OSError, ValueError, AttributeError):
        return []
    return out


def _estimates() -> dict:
    """Expected machine time of gate 2: the median of the measured showcase runs (idle laptop), else the evaluation's
    one measured run, else a typical value."""
    import statistics
    runs = _showcase_runs()
    ev = core.eval_summary() or {}
    c1 = (ev.get("showcase_changes") or {}).get(CHANGE_ID) or {}
    total = (c1.get("machine_time_s") or {}).get("total")
    if runs:
        s, basis = statistics.median(runs), "median"
    elif total:
        s, basis = float(total), "measured"
    else:
        s, basis = 13.0, "typical"
    return {"analyse_s": _analyse_s(), "implement_s": round(s, 2), "implement_basis": basis,
            "implement_runs": len(runs)}


@functools.lru_cache(maxsize=4)
def _change_view(sig: str, dsig: str) -> dict:  # noqa: ARG001 - dsig is part of the cache key
    facts = _facts(sig)
    c1 = state.changes().get(CHANGE_ID)
    co = state.change_orders().get(CO_ID, {})
    co_sig = _last(sig, lambda r: r.get("event") == "approved"
                   and (r.get("payload") or {}).get("object") == f"regulatory delta {C1_NOTICE}")
    release = [_signature_view(r) for r in core.ledger_records(sig)
               if r.get("event") in ("approved", "released") and (r.get("payload") or {}).get("change_id") == CHANGE_ID]
    return {"change_id": CHANGE_ID, "notice_id": C1_NOTICE, "facts": facts, "stage": facts["stage"],
            "co": _co_view(co), "co_signature": _signature_view(co_sig) if co_sig else None,
            "impact": _impact_view(sig) if facts["has_target"] else None,
            "map": {"cells": _cells(sig), "skus": _skus(sig), "markets": list(MARKETS), "packs": list(PACKS)},
            "result": _result_view(c1) if c1 else None, "release": release, "audit": _audit(sig),
            "signers": {"co": SIGNERS_CO, "release": SIGNERS_RELEASE}, "estimates": _estimates()}


@router.get("/change")
def change_view() -> dict:
    """Change C1 end to end: pipeline facts, CO-0001, impact (graph traversal + the 45-label map), result, release
    e-signatures and the audit trail of the change."""
    return _change_view(core.state_sig(), _deltas_sig())


# ----------------------------------------------------------------------------- the three human gates
@router.post("/approve")
def approve_change_order(body: ApproveBody | None = None) -> dict:
    """Gate 1 - simulated RA e-signature on the delta; a symbol change approves change order CO-0001."""
    nid = (body.notice_id if body else None) or C1_NOTICE
    _notice_or_404(nid)
    res = _delta_raw(nid)
    if not res:
        raise _refuse(f"analyse {nid} first — RA signs a validated rule delta, not a notice")
    if not res.get("target"):
        raise _refuse(f"{nid} has no label-content impact — there is no change order to approve")
    if CHANGE_ID in state.changes():
        raise _refuse(f"{CHANGE_ID} is already implemented — {CO_ID} was approved before")
    if state.change_orders().get(CO_ID, {}).get("status") == "APPROVED" and res.get("approved"):
        raise _refuse(f"{CO_ID} is already approved")
    jobs.run_now(lambda: regwatch.approve(nid))
    sig = core.state_sig()
    rec = _last(sig, lambda r: r.get("event") == "approved" and (r.get("payload") or {}).get("object") == f"regulatory delta {nid}")
    return {"ok": True, "change_order": _co_view(state.change_orders().get(CO_ID, {})),
            "signature": _signature_view(rec) if rec else None}


@router.post("/implement")
def implement_change() -> dict:
    """Gate 2 - recompile + blind verification + redline of every affected label (change C1), in a child process
    (~13 s); poll /api/jobs/{id} for the live ledger records."""
    if CHANGE_ID in state.changes():
        raise _refuse(f"{CHANGE_ID} is already implemented")
    co = state.change_orders().get(CO_ID, {})
    if co.get("status") != "APPROVED":
        raise _refuse(f"{CO_ID} is {co.get('status') or 'not approved'} — RA must e-sign it first (gate 1)")
    res = _delta_raw(C1_NOTICE)
    if not res or not res.get("approved"):
        raise _refuse(f"the {C1_NOTICE} delta is not approved by RA — e-sign {CO_ID} first (gate 1)")
    n = None
    try:
        n = _change_view(core.state_sig(), _deltas_sig())["impact"]["variant_count"]
    except (TypeError, KeyError):
        pass
    label = f"Recompile & verify {n} labels (C1)" if n else "Recompile & verify (C1)"
    return jobs.start_cli("implement-regwatch", C1_NOTICE, label=label, timeout=600)


@router.post("/release")
def release_change() -> dict:
    """Gate 3 - simulated RA + QA e-signatures on the new label versions (bound to their PDF sha256), then release."""
    rec = state.changes().get(CHANGE_ID)
    if not rec:
        raise _refuse(f"{CHANGE_ID} is not implemented yet — recompile and verify first (gate 2)")
    if str(rec.get("status", "")).startswith("approved"):
        raise _refuse(f"{CHANGE_ID} is already approved and released")
    try:
        out = jobs.run_now(lambda: changes.approve_change(CHANGE_ID))
    except changes.ChangeRefused as exc:
        raise _refuse(str(exc)) from None
    sig = core.state_sig()
    sigs = [_signature_view(r) for r in core.ledger_records(sig)
            if r.get("event") in ("approved", "released") and (r.get("payload") or {}).get("change_id") == CHANGE_ID]
    return {"ok": True, "status": out.get("status"), "records": sigs}


# ----------------------------------------------------------------------------- evidence
def _bbox(b: list, w: int, h: int) -> dict:
    x0, y0, x1, y1 = b
    return {"x": round(x0 / w, 5), "y": round(y0 / h, 5), "w": round((x1 - x0) / w, 5), "h": round((y1 - y0) / h, 5)}


@router.get("/redline/{vid}")
def redline_detail(vid: str) -> dict:
    """Redline evidence of one variant of C1: numbered change regions (pixel diff) with their semantic changes,
    text / barcode / symbol diffs, both label versions and the engine's annotated redline image."""
    c1 = state.changes().get(CHANGE_ID)
    if not c1:
        raise HTTPException(404, f"{CHANGE_ID} is not implemented — no redlines yet")
    r = c1.get("result") or {}
    red = next((x for x in r.get("redlines") or [] if x.get("variant_id") == vid), None)
    if not red:
        raise HTTPException(404, f"no redline for {vid} in {CHANGE_ID}")
    before, after = (r.get("versions") or {}).get(vid, [None, None])[:2]
    d = C.label_dir(vid)
    png = Path(red["png"]) if Path(red["png"]).is_absolute() else C.ROOT / red["png"]
    data = _json_or_none(png.with_suffix(".json")) or {}
    sz = _size(d / f"{after}.png") or _size(d / f"{before}.png") or (1, 1)
    w, h = sz
    chs = []
    for ch in data.get("changes", []):
        b = ch.get("bbox_px") or [0, 0, 0, 0]
        bw, bh = max(1, b[2] - b[0]), max(1, b[3] - b[1])
        kinds = ch.get("kinds") or []
        chs.append({"n": ch.get("n"), "kinds": kinds, "bbox_px": b, "bbox": _bbox(b, w, h),
                    "magnify": bool(set(kinds) - {"text", "revision"}) or bw / bh < 6,
                    "items": [{"kind": i.get("kind"), "before": _fix(i.get("before")), "after": _fix(i.get("after"))}
                              for i in ch.get("items") or []]})
    sym = [{"before": (s.get("before") or "").upper().replace("_", " ") or None,
            "after": (s.get("after") or "").upper().replace("_", " ") or None} for s in data.get("symbol_changes", [])]
    sku, mk, pk = C.split_variant(vid)
    # the two versions as they stand NOW (the engine image keeps the words of the day it was drawn): the previous one
    # is released, or awaiting release when an earlier unreleased change made it; the new one is proposed until RA + QA
    # release it
    done = str(c1.get("status", "")).startswith("approved")
    was = ("previous release" if done else
           "awaiting release" if before in changes.awaiting_release().get(vid, set()) else "released")
    labels = [f"{before} · {was}", f"{after} · {'released' if done else 'proposed'}"]
    return {"variant_id": vid, "sku": sku, "market": mk, "pack": pk, "title": data.get("title"),
            "subtitle": data.get("subtitle"), "labels": labels,
            "changed_pixels_pct": data.get("changed_pixels_pct"), "regions": data.get("regions"), "changes": chs,
            "text_changes": [{k: _fix(v) for k, v in t.items()} for t in data.get("text_changes", [])],
            "barcode_changes": data.get("barcode_changes", []), "symbol_changes": sym,
            "image": {"w": w, "h": h},
            "before": {"version": before, "url": core.file_url(d / f"{before}.png"),
                       "preview": core.file_url(d / f"{before}.png", 1400),
                       "pdf_sha256": (data.get("a") or {}).get("pdf_sha256")},
            "after": {"version": after, "url": core.file_url(d / f"{after}.png"),
                      "preview": core.file_url(d / f"{after}.png", 1400),
                      "pdf_sha256": (data.get("b") or {}).get("pdf_sha256")},
            "report": {"url": core.file_url(png), "preview": core.file_url(png, 1600)}}


_GLYPH_LOCK = threading.Lock()


@functools.lru_cache(maxsize=32)
def _glyph_png(gid: str, h: int) -> bytes:
    from PIL import Image
    from labeltwin import symbols
    # sync routes run in a thread pool and fontTools loads font tables lazily (not thread-safe): the page asks for
    # both glyphs at once, so two first renders raced into KeyError('cmap') -> render one at a time
    with _GLYPH_LOCK:
        img = symbols.render(gid, h)
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "PNG", optimize=True)
    return buf.getvalue()


@router.get("/glyph/{gid}")
def glyph(gid: str, h: int = Query(160, ge=24, le=480)) -> Response:
    """An ISO 15223-1 glyph exactly as the compiler prints it (labeltwin.symbols), e.g. ec_rep / eu_rep."""
    from labeltwin import symbols
    if gid not in symbols.GLYPHS:
        raise HTTPException(404, f"unknown glyph {gid}")
    return Response(_glyph_png(gid, h), media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})
