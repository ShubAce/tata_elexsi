"""Cockpit (Studio start page): the 45-label portfolio wall, portfolio health, the six human-gated agents,
change status C1-C3, recent audit events, one label's detail sheet and a live blind re-verification.

    GET  /api/cockpit/overview          header chips, health, integrity, evaluation, graph, agents + human gates,
                                        changes C1-C3, recent ledger events
    GET  /api/cockpit/portfolio         every label variant (latest version, verdict, thumbnail) + markets / packs / sizes
    GET  /api/cockpit/label/{variant}   one label: previews of every version, verification summary, Label-BOM facts,
                                        the label's own ledger history, links
    POST /api/cockpit/reverify          background job: the blind Verify agent re-checks the latest version of every
                                        label (one ledger record per label, streamed while the job runs)

The re-verification runs in a child process (``python -m api.routes.cockpit reverify``) with a process pool, exactly
the engine's verifier (:func:`labeltwin.verify.verify_variant`); every finished label is appended to the ledger at
once, so the browser sees the records arrive one by one. All data is synthetic (``C.SYNTHETIC_NOTICE``).
"""
from __future__ import annotations

import functools
import json
import os
import subprocess
import sys
import time
from collections import Counter
from typing import Any

from fastapi import APIRouter, HTTPException

from labeltwin import config as C
from labeltwin import graph, layout, masterdata, state

from .. import core, jobs

router = APIRouter(prefix="/api/cockpit", tags=["cockpit"])

MARK = "@@RESULT@@"
REVERIFY_KIND = "cockpit-reverify"
TRIGGER = "LabelTwin Studio cockpit: re-verify portfolio"
PACK_SHORT = {"UNIT": "Unit", "BOX": "Box", "SHIPPER": "Shipper"}

# change id -> (change order, short title, what triggers it, where to act in the Studio)
CHANGES = (
    ("C1", "CO-0001", "Authorised-rep symbol EC REP → EU REP", "ISO 15223-1 Amd 1:2025 · notice RW-001",
     "/reg-watch", "Reg-Watch"),
    ("C2", "CO-0002", "Shelf life 36 → 60 months", "plain-language request · lots from 2026-12-01",
     "/prompt", "Prompt-to-Label"),
    ("C3", "CO-0003", "RBP warning states the rated burst pressure", "CAPA-0007 · vendor translations",
     "/translation-qa", "Translation QA"),
)

# agent name (core.AGENTS) -> (key, Studio page where its work is seen)
AGENT_META = {
    "Reg-Watch": ("regwatch", "/reg-watch"),
    "Impact": ("impact", "/reg-watch"),
    "Author (GenAI)": ("author", "/prompt"),
    "Design": ("design", "/knowledge-graph"),
    "Translate": ("translate", "/translation-qa"),
    "Verify": ("verify", "/inspector"),
}

# human gates on an agent's output (simulated e-signatures in the ledger, classified by :func:`_gate_key`)
GATES = (
    {"key": "delta", "after": "regwatch", "who": "RA", "title": "Rule delta e-signed",
     "text": "Regulatory Affairs e-signs the validated rule delta (and its change order) before any label changes."},
    {"key": "phrase", "after": "author", "who": "RA + linguists", "title": "New phrases e-signed",
     "text": "GenAI drafts stay PENDING: nothing prints until RA approves the English source and a linguist "
             "approves each translation."},
    {"key": "translation", "after": "translate", "who": "Linguists", "title": "Translations e-signed",
     "text": "Translations must pass Translation QA; each language is then e-signed by a linguist before it is "
             "compiled."},
    {"key": "release", "after": "verify", "who": "RA + QA", "title": "Release e-signed",
     "text": "Verified label versions are released only after RA and QA e-sign the exact PDF hashes."},
)


# ----------------------------------------------------------------------------- helpers
def _pack_label(pack: str | None) -> str:
    """'ISO15223-1:2021+A1:2025' -> 'ISO 15223-1:2021+A1:2025' (display form)."""
    return str(pack or "").replace("ISO15223-1:", "ISO 15223-1:")


def _rep_symbol(pack: str | None) -> str:
    return "EU REP" if str(pack or "").endswith("A1:2025") else "EC REP"


def eu_packs() -> dict:
    """The EU symbol pack of the labels in force and, between gate 2 and gate 3 of a symbol change, the pack of the new
    label versions that await release. Implementing the change (gate 2) already makes the new pack the active one for
    new label versions; the labels in force change only with the RA + QA release e-signatures (gate 3)."""
    act = str(state.active().get("symbol_pack", {}).get("EU", ""))
    cos = state.change_orders()
    for cid, rec in sorted(state.changes().items()):
        if rec.get("type") != "symbol_version_change" or str(rec.get("status", "")).startswith("approved"):
            continue
        scope = (cos.get(rec.get("change_order")) or {}).get("scope") or {}
        old = scope.get("from_pack")
        if scope.get("market") == "EU" and old and old != act:
            vers = sorted({v[1] for v in ((rec.get("result") or {}).get("versions") or {}).values() if len(v) > 1})
            return {"released": old, "pending": act, "change_id": cid, "change_order": rec.get("change_order"),
                    "versions": vers}
    return {"released": act, "pending": None, "change_id": None, "change_order": None, "versions": []}


def eu_label_fields() -> dict:
    """Sidebar form for GET /api/system/state: 'eu_label' = the labels in force ('2021 · EC REP'), 'eu_label_pending' =
    the new versions awaiting release ('A1:2025 · EU REP', None when nothing waits)."""
    def short(pack: str | None) -> str:
        return "A1:2025 · EU REP" if str(pack or "").endswith("A1:2025") else "2021 · EC REP"
    eup = eu_packs()
    return {"eu_label": short(eup["released"]),
            "eu_label_pending": short(eup["pending"]) if eup["pending"] else None}


def _vnum(version: str | None) -> int:
    try:
        return int(str(version)[1:].split("-")[0])
    except (TypeError, ValueError):
        return 0


def _brief(rec: dict) -> dict:
    """A ledger record for a list: the view without its (possibly large) payload, plus a few display keys."""
    from .audit import actor_text, summary   # display text: plain plurals, em dashes, the change order named
    v = core.record_view(rec)
    v["summary"] = summary(rec)
    v["actor"] = actor_text(rec)
    p = v.pop("payload", {}) or {}
    v["verdict"] = p.get("verdict") if rec.get("event") == "verify" else None
    v["version"] = p.get("version") if isinstance(p.get("version"), str) else None
    v["change_id"] = p.get("change_id")
    v["gate"] = _gate_key(rec) if rec.get("event") == "approved" and v.get("actor_type") == "human" else None
    v["signature"] = (rec.get("actor", {}).get("signature") or {}).get("meaning")
    return v


def _gate_key(rec: dict) -> str:
    """Which human gate an 'approved' record belongs to (see GATES)."""
    p = rec.get("payload") or {}
    obj = str(p.get("object") or "")
    if obj.startswith("regulatory delta"):
        return "delta"
    if obj.startswith("phrase"):
        return "translation" if p.get("change_id") else "phrase"
    return "release"


def _touches(rec: dict, vid: str) -> bool:
    p = rec.get("payload") or {}
    if p.get("variant_id") == vid:
        return True
    vs = p.get("variants")
    return isinstance(vs, (list, tuple)) and vid in vs


def _labels(sig: str) -> list[dict]:
    """Portfolio rows in wall order: market, pack level, size."""
    mo = {m: i for i, m in enumerate(C.MARKETS)}
    po = {p: i for i, p in enumerate(C.PACK_LEVELS)}
    return sorted(core.portfolio(sig), key=lambda r: (mo.get(r["market"], 9), po.get(r["pack"], 9), r["sku"]))


def _settled(fn, *args):
    """Read through a re-verification that is rewriting verify reports right now (the engine writes them in place):
    a torn JSON read is retried a few times instead of failing the request. Reads never take the engine lock."""
    for attempt in range(5):
        try:
            return fn(*args)
        except (ValueError, OSError):          # json.JSONDecodeError is a ValueError
            if attempt == 4:
                raise
            time.sleep(0.12)
    return None


@functools.lru_cache(maxsize=16)
def _size_mm(pack: str, market: str) -> list[float] | None:
    """Physical label size [width, height] in mm from the engine's pack template (unit 100 x 60, box 150 x 90 ...)."""
    try:
        return list(layout.load_template(pack, market)[1]["size_mm"])
    except Exception:  # noqa: BLE001 - a missing template only costs the true-scale layout
        return None


# ----------------------------------------------------------------------------- overview
@functools.lru_cache(maxsize=8)
def _overview(sig: str, eval_sig: str) -> dict:  # noqa: ARG001 - eval_sig keys the cache on the evaluation file
    rows = _labels(sig)
    built = [r for r in rows if r["latest"]]
    verdicts = Counter(r["verdict"] or "not verified" for r in built)
    policy = sum(1 for r in built if r.get("verdict_note"))
    passed = sum(1 for r in built if r["verdict"] == "PASS" and not r.get("verdict_note"))
    failed = sum(1 for r in built if str(r["verdict"] or "").startswith("FAIL"))
    warned = sum(1 for r in built if r["verdict"] and r["verdict"] != "PASS" and not str(r["verdict"]).startswith("FAIL")
                 and not r.get("verdict_note"))
    not_verified = sum(1 for r in built if not r["verdict"])

    eup = eu_packs()
    eu, pend = eup["released"], eup["pending"]
    ch = core.chain(sig)
    arts = core.artifacts(sig)
    gst = graph.stats(core.kg(sig))
    recs = list(core.ledger_records(sig))

    ev = core.eval_summary() or {}
    cm, cl, gate = ev.get("critical_main") or {}, ev.get("clean") or {}, ev.get("gate") or {}
    evaluation = None
    if cm:
        evaluation = {"lower_95": cm.get("lower_95_one_sided"), "caught": cm.get("caught"), "n": cm.get("n"),
                      "classes": cm.get("classes"), "false_alarms": cl.get("false_alarms"),
                      "n_clean": cl.get("n_clean"), "fa_upper_95": cl.get("upper_95_one_sided"),
                      "gate_target": gate.get("critical_recall_lower_bound"),
                      "gate_label_level": gate.get("passed_label_level"),
                      "gate_artwork_level": gate.get("passed_artwork_level"), "scope": gate.get("scope")}

    agents = []
    for a in core.agent_activity(sig):
        key, href = AGENT_META.get(a["agent"], (a["agent"].lower(), "/audit-trail"))
        agents.append({"key": key, "name": a["agent"], "role": a["role"], "events": a["events"],
                       "kinds": a["kinds"], "last": a["last"], "href": href})

    humans = [r for r in recs if r.get("event") == "approved" and r.get("actor", {}).get("type") == "human"]
    by_gate = Counter(_gate_key(r) for r in humans)
    gates = [{**g, "count": by_gate.get(g["key"], 0)} for g in GATES]
    rel = [r for r in recs if r.get("event") == "released"]
    released = {"events": len(rel), "labels": sum(len((r.get("payload") or {}).get("variants") or []) for r in rel)}

    chg, cos = state.changes(), state.change_orders()
    changes = []
    for cid, co_id, title, trigger, href, page in CHANGES:
        rec, co = chg.get(cid), cos.get(co_id, {})
        status = "open" if not rec else "done" if str(rec.get("status", "")).startswith("approved") else "implemented"
        changes.append({"id": cid, "change_order": co_id, "title": title, "trigger": trigger, "status": status,
                        "raw_status": (rec or {}).get("status"), "co_status": co.get("status"),
                        "variants": ((rec or {}).get("impact") or {}).get("variant_count"),
                        "machine_s": ((rec or {}).get("timing_s") or {}).get("total"),
                        "href": href, "page": page})

    last_verify = next((r for r in reversed(recs) if r.get("event") == "verify"), None)
    return {
        "sig": sig,
        "notice": C.SYNTHETIC_NOTICE,
        # EU labels in force = the released pack; a symbol change between gate 2 and gate 3 is shown apart as pending
        "header": {"eu_pack": eu, "eu_label": f"{_pack_label(eu)} · {_rep_symbol(eu)}", "eu_rep": _rep_symbol(eu),
                   "eu_pack_pending": pend,
                   "eu_label_pending": f"{_pack_label(pend)} · {_rep_symbol(pend)}" if pend else None,
                   "eu_rep_pending": _rep_symbol(pend) if pend else None,
                   "eu_pending_versions": eup["versions"], "eu_pending_change": eup["change_id"],
                   "eu_pending_change_order": eup["change_order"]},
        "health": {"variants": len(rows), "built": len(built), "not_built": len(rows) - len(built),
                   "skus": len({r["sku"] for r in rows}), "markets": len({r["market"] for r in rows}),
                   "packs": len({r["pack"] for r in rows}), "verdicts": dict(verdicts), "passed": passed,
                   "policy_notes": policy, "warnings": warned, "failed": failed, "not_verified": not_verified,
                   "printed": sum(r.get("printed", 0) for r in built), "traced": sum(r.get("traced", 0) for r in built),
                   "elements": sum(r.get("elements", 0) for r in built),
                   "changed": sum(1 for r in built if _vnum(r["latest"]) > 1),
                   "last_verified": last_verify.get("ts") if last_verify else None},
        "integrity": {"ledger_ok": bool(ch.get("ok")), "records": ch.get("count", 0), "head": ch.get("head"),
                      "anchors": (ch.get("anchors") or {}).get("count", 0), "first_bad_index": ch.get("first_bad_index"),
                      "problems": [p.get("issue") for p in (ch.get("problems") or [])[:3]],
                      "artifacts_ok": bool(arts.get("ok")), "artifacts_checked": arts.get("checked", 0),
                      "artifact_problems": [p.get("issue") for p in (arts.get("problems") or [])[:3]]},
        "graph": {"nodes": gst["nodes"], "edges": gst["edges"]},
        "evaluation": evaluation,
        "agents": agents,
        "gates": gates,
        "signatures": len(humans),
        "released": released,
        "changes": changes,
        "events": [_brief(r) for r in reversed(recs[-8:])],
    }


@router.get("/overview")
def overview() -> dict:
    """Everything around the wall: header chips, health, integrity, evaluation, agents + gates, changes, events."""
    p, _ = core.eval_paths()
    return _settled(lambda: _overview(core.state_sig(), core.file_sig(p)))


# ----------------------------------------------------------------------------- portfolio wall
@functools.lru_cache(maxsize=8)
def _portfolio(sig: str) -> dict:
    md = masterdata.load()
    act = state.active().get("symbol_pack", {})
    eup = eu_packs()
    rows = _labels(sig)
    labels = [{"variant_id": r["variant_id"], "sku": r["sku"], "market": r["market"], "pack": r["pack"],
               "ref": r["ref"], "size": r["size"], "latest": r["latest"], "versions": r.get("versions") or [],
               "verdict": r["verdict"], "verdict_note": r.get("verdict_note"), "risk": r.get("risk"),
               "counts": r.get("counts"), "symbol_pack": r.get("symbol_pack"), "evaluated_on": r.get("evaluated_on"),
               "thumb": r.get("png_thumb"), "changed": _vnum(r["latest"]) > 1,
               "size_mm": _size_mm(r["pack"], r["market"])} for r in rows]
    markets = []
    for m in C.MARKETS:
        mine = [r for r in rows if r["market"] == m]
        info = md.markets.get(m, {})
        # the pack of the labels in force; new versions of a symbol change that await release (gate 3) come apart
        inforce = eup["released"] if m == "EU" else act.get(m)
        pending = ({"symbol_pack": eup["pending"], "symbol_label": _pack_label(eup["pending"]),
                    "rep": _rep_symbol(eup["pending"]), "versions": eup["versions"], "change_id": eup["change_id"]}
                   if m == "EU" and eup["pending"] else None)
        markets.append({"id": m, "name": info.get("name", m), "regulator": info.get("regulator"),
                        "languages": info.get("languages", []), "symbol_pack": inforce,
                        "symbol_label": _pack_label(inforce), "rep": _rep_symbol(inforce) if m == "EU" else None,
                        "pending": pending,
                        "count": len(mine), "passed": sum(1 for r in mine if r["verdict"] == "PASS"),
                        "changed": sum(1 for r in mine if _vnum(r["latest"]) > 1)})
    packs = [{"id": p, "name": md.pack_levels.get(p, {}).get("name", p), "short": PACK_SHORT.get(p, p.title()),
              "barcode": md.pack_levels.get(p, {}).get("barcode"), "size_mm": _size_mm(p, C.MARKETS[0]),
              "count": sum(1 for r in rows if r["pack"] == p)} for p in C.PACK_LEVELS]
    sizes = [{"sku": s, "ref": md.skus[s].ref, "description": md.skus[s].description,
              "diameter_mm": md.skus[s].diameter_mm, "length_mm": md.skus[s].length_mm} for s in sorted(md.skus)]
    return {"sig": sig, "labels": labels, "markets": markets, "packs": packs, "sizes": sizes,
            "family": "PTCA balloon catheter RX"}


@router.get("/portfolio")
def portfolio() -> dict:
    """The wall: every label variant (latest version, verdict, w=480 thumbnail, physical size) + the grouping
    dimensions."""
    return _settled(lambda: _portfolio(core.state_sig()))


# ----------------------------------------------------------------------------- one label (detail sheet)
@functools.lru_cache(maxsize=64)
def _label(vid: str, sig: str) -> dict | None:
    row = next((r for r in core.portfolio(sig) if r["variant_id"] == vid), None)
    if row is None:
        return None
    md = masterdata.load()
    d = C.label_dir(vid)
    sku = md.skus.get(row["sku"])
    out: dict[str, Any] = {
        "variant_id": vid, "sku": row["sku"], "market": row["market"], "pack": row["pack"], "ref": row["ref"],
        "size": row["size"], "description": sku.description if sku else None,
        "market_name": md.markets.get(row["market"], {}).get("name", row["market"]),
        "languages": md.markets.get(row["market"], {}).get("languages", []),
        "pack_name": md.pack_levels.get(row["pack"], {}).get("name", row["pack"]),
        "barcode": md.pack_levels.get(row["pack"], {}).get("barcode"),
        "latest": row["latest"], "verdict": row["verdict"], "verdict_note": row.get("verdict_note"),
        "risk": row.get("risk"), "counts": row.get("counts"), "mdr": row.get("mdr"),
        "evaluated_on": row.get("evaluated_on"),
        "links": {"knowledge_graph": f"/knowledge-graph?variant={vid}", "inspector": f"/inspector?variant={vid}",
                  "pdf": row.get("pdf_url")},
        "versions": [], "facts": None, "report": None, "history": [],
    }
    if not row["latest"]:
        return out
    boms = core.bom(vid, sig) or {"versions": {}}
    for v in row.get("versions") or []:
        b = boms["versions"].get(v, {})
        vp = d / f"{v}_verify.json"
        rep = C.read_json(vp) if vp.exists() else {}
        out["versions"].append({"version": v, "latest": v == row["latest"], "symbol_pack": b.get("symbol_pack"),
                                "verdict": rep.get("verdict"), "verdict_note": rep.get("verdict_note"),
                                "preview": core.file_url(d / f"{v}.png", 1400), "full": core.file_url(d / f"{v}.png"),
                                "proof": core.file_url(d / f"{v}_verify.png", 1400),
                                "proof_full": core.file_url(d / f"{v}_verify.png"),
                                "pdf": core.file_url(d / f"{v}.pdf"),
                                "evaluated_on": rep.get("evaluated_on")})
    b = boms["versions"].get(row["latest"], {})
    out["facts"] = {"part_no": row.get("part_no"), "template": row.get("template"),
                    "symbol_pack": row.get("symbol_pack"), "symbol_label": _pack_label(row.get("symbol_pack")),
                    "rule_packs": row.get("rule_packs") or {}, "layout_scale": row.get("layout_scale"),
                    "min_font_pt": row.get("min_font"), "elements": row.get("elements"),
                    "printed": row.get("printed"), "traced": row.get("traced"),
                    "not_applicable": len(b.get("not_applicable_clauses") or []),
                    "master_data": b.get("master_data") or {}, "spec_sha256": row.get("spec_sha"),
                    "pdf_sha256": row.get("pdf_sha")}
    vp = d / f"{row['latest']}_verify.json"
    if vp.exists():
        rep = C.read_json(vp)
        by_pack: dict[str, dict[str, int]] = {}
        for c in rep.get("checks", []):
            pk = str(c.get("pack", "")).split("@")[0]
            by_pack.setdefault(pk, {}).setdefault(c.get("status", "?"), 0)
            by_pack[pk][c.get("status", "?")] += 1
        out["report"] = {
            "verdict": rep.get("verdict"), "verdict_note": rep.get("verdict_note"),
            "regulatory_status": rep.get("regulatory_status"), "risk": rep.get("risk_score"),
            "risk_partial": rep.get("risk_partial"), "counts": rep.get("counts"), "mdr_23_2": rep.get("mdr_23_2"),
            "mdr_23_3": rep.get("mdr_23_3"), "lot": rep.get("lot"), "identified_by": rep.get("identified_by"),
            "batch_identified_by": rep.get("batch_identified_by"), "evaluated_on": rep.get("evaluated_on"),
            "blind": rep.get("blind"), "symbols": len(rep.get("symbols_detected") or []),
            "barcodes": len(rep.get("barcodes") or []), "ms": (rep.get("timing_ms") or {}).get("total"),
            "by_pack": by_pack,
            "findings": [{"id": c.get("id"), "ref": c.get("ref"), "status": c.get("status"),
                          "severity": c.get("severity"), "title": c.get("title"),
                          "basis": str(c.get("basis") or "").split(" (")[0], "message": c.get("message")}
                         for c in rep.get("checks", []) if c.get("status") in ("fail", "warn")][:12],
        }
    recs = [r for r in core.ledger_records(sig) if _touches(r, vid)]
    out["history"] = [_brief(r) for r in reversed(recs[-14:])]
    out["history_total"] = len(recs)
    return out


@router.get("/label/{variant_id}")
def label(variant_id: str) -> dict:
    """One label variant for the detail sheet (404 for an unknown variant id)."""
    res = _settled(lambda: _label(variant_id, core.state_sig()))
    if res is None:
        raise HTTPException(404, f"unknown label variant '{variant_id}'")
    return res


# ----------------------------------------------------------------------------- live blind re-verification
def _run_reverify_child() -> dict:
    """Run :func:`_reverify` in a child process (keeps the API responsive); returns its result or raises."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    p = subprocess.run([sys.executable, "-m", "api.routes.cockpit", "reverify"], cwd=str(C.ROOT), env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    for line in reversed((p.stdout or "").splitlines()):
        if line.startswith(MARK):
            res = json.loads(line[len(MARK):])
            if res.get("ok"):
                return res
            raise RuntimeError(res.get("error") or "re-verification failed")
    tail = " | ".join(((p.stderr or p.stdout or "").strip().splitlines())[-4:])
    raise RuntimeError(tail or f"re-verification exited with code {p.returncode}")


@router.post("/reverify")
def reverify() -> dict:
    """Start the blind re-verification of the latest version of every label (409 while another job writes)."""
    n = sum(1 for r in core.portfolio(core.state_sig()) if r["latest"])
    if not n:
        raise HTTPException(409, {"refused": True, "message": "No compiled labels to verify — the portfolio is empty."})
    return jobs.start_call(REVERIFY_KIND, f"Re-verify {n} labels (blind)", _run_reverify_child, mutating=True)


def _reverify() -> dict:
    """Child-process body: verify every label's latest version in a process pool; one ledger record per label
    as soon as it is done (same payload as :func:`labeltwin.verify.verify_all`, plus the trigger). Each task runs
    through :func:`labeltwin.pipeline.run_portable`: an error a worker raises arrives here readably (a MuPDF error
    as a WorkerError naming it), never as "cannot pickle 'SwigPyObject' object"."""
    from concurrent.futures import ProcessPoolExecutor, as_completed

    from labeltwin import ledger, pipeline, verify

    targets = [(v, state.latest_version(v)) for v in masterdata.load().variants()]
    targets = [(v, ver) for v, ver in targets if ver]
    if not targets:
        return {"ok": False, "error": "no compiled labels to verify"}
    workers = min(len(targets), max(1, (os.cpu_count() or 2) - 2), 16)
    t0 = time.perf_counter()
    verdicts: Counter = Counter()
    ms = []
    task = verify._worker  # noqa: SLF001 - the engine's own pool worker
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(pipeline.run_portable, task, t, "verify"): t for t in targets}
        for f in as_completed(futs):
            vid, ver = futs[f]
            r = f.result()
            ledger.append("verify", {"variant_id": vid, "version": ver, "verdict": r["verdict"],
                                     "risk_score": r["risk_score"], "report_sha256": r["report_sha256"],
                                     "failed_checks": [x["id"] for x in r["failed"]], "trigger": TRIGGER},
                          actor={"type": "agent", "id": "Verify agent (blind)"})
            verdicts[r["verdict"]] += 1
            ms.append((r.get("timing_ms") or {}).get("total") or 0)
    return {"ok": True, "count": len(targets), "verdicts": dict(verdicts), "workers": workers,
            "wall_s": round(time.perf_counter() - t0, 2), "mean_ms_per_label": round(sum(ms) / max(len(ms), 1), 1),
            "versions": dict(Counter(ver for _, ver in targets))}


if __name__ == "__main__":
    if sys.argv[1:2] != ["reverify"]:
        print("usage: python -m api.routes.cockpit reverify")
        sys.exit(2)
    try:
        result = _reverify()
    except Exception as exc:  # noqa: BLE001 - reported to the job as its error (one readable line)
        import traceback

        from labeltwin.pipeline import describe_failure
        traceback.print_exc()
        result = {"ok": False, "error": describe_failure(exc)}
    print(MARK + json.dumps(result, ensure_ascii=True, default=str), flush=True)
    sys.exit(0 if result.get("ok") else 1)
