"""Change implementation - approved change request -> state -> recompile -> verify -> redline -> ledger.

Every change must reference an APPROVED QMS change order whose scope matches the request
(:func:`check_change_order`); otherwise it is refused with the reason. Three kinds are implemented:

* ``symbol_version_change`` (C1): adopt a symbol-pack version for a market; affected labels are
  recompiled as new label versions, verified, and redlined against the previous version (labelled released, or
  awaiting release when an earlier change made it and RA + QA have not signed it yet).
* ``master_data_change`` of the ERP shelf life (C2): validated design data with an effectivity date;
  NO artwork change - use-by date and GS1 AI (17) are recomputed for lots made on/after the
  effectivity date (print proofs per variant), every affected variant is re-verified.
* ``phrase_change`` (C3): new approved phrase version after Translation QA and linguist approval;
  affected labels are recompiled, verified and redlined.

Machine time is measured per step. Approval (RA + QA e-signatures) is a separate human step
(:func:`approve_change`), simulated in the CLI showcase.
"""
from __future__ import annotations

import functools
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import config as C
from . import graph, impact, ledger, masterdata, pipeline, redline, state, verify
from .compiler import build_spec, render_spec, static_content_hash
from .rules import RuleEngine

CHANGES_OUT = C.OUT / "changes"


class ChangeRefused(Exception):
    """The change cannot be implemented (no/unsuitable change order, failed QA, ...)."""


def _workers(n: int, workers: int | None) -> int:
    return max(1, min(n, workers or max(1, (os.cpu_count() or 2) - 2), 16))


_VERBS = {"_redline_job": "redline", "_reverify_job": "re-verify", "_c2_job": "print proofs"}


def _pmap(fn, jobs: list, workers: int | None) -> list:
    """``[fn(j) for j in jobs]`` in worker processes. Every task runs through :func:`pipeline.run_portable`: an error a
    worker raises reaches this process as itself (ChangeRefused stays ChangeRefused) or, if it does not pickle (a MuPDF
    error), as a readable :class:`pipeline.WorkerError`, never as "cannot pickle 'SwigPyObject' object"."""
    w = _workers(len(jobs), workers)
    if w > 1 and len(jobs) > 1:
        task = functools.partial(pipeline.run_portable, fn, verb=_VERBS.get(fn.__name__, ""))
        with ProcessPoolExecutor(max_workers=w) as ex:
            return list(ex.map(task, jobs))
    return [fn(j) for j in jobs]


class _Timer:
    def __init__(self):
        self.t0 = self.t = time.perf_counter()
        self.laps: dict[str, float] = {}

    def lap(self, name: str) -> None:
        now = time.perf_counter()
        self.laps[name] = round(self.laps.get(name, 0.0) + now - self.t, 2)
        self.t = now

    def result(self) -> dict:
        return {**self.laps, "total": round(time.perf_counter() - self.t0, 2)}


# ----------------------------------------------------------------------------- change orders
def check_change_order(cr: dict) -> dict:
    """The referenced change order must exist, be APPROVED and match the request's scope."""
    co_id = cr.get("change_order")
    if not co_id:
        raise ChangeRefused("no change order referenced — every label change needs an approved QMS change order")
    co = state.change_orders().get(co_id)
    if co is None:
        raise ChangeRefused(f"change order {co_id} not found in the QMS change-control register")
    if co.get("status") != "APPROVED":
        raise ChangeRefused(f"change order {co_id} is {co.get('status')} — only APPROVED change orders can be implemented")
    scope, d = co.get("scope", {}), cr.get("detail", {})
    if scope.get("kind") != cr["type"]:
        raise ChangeRefused(f"{co_id} covers a {scope.get('kind')}, not a {cr['type']}")
    keys = {"symbol_version_change": ("market", "symbol", "to_pack"), "master_data_change": ("field", "from", "to"),
            "phrase_change": ("phrase_id", "to_version")}[cr["type"]]
    bad = [f"{k}: requested {d.get(k)!r}, approved {scope.get(k)!r}" for k in keys
           if k in scope and str(d.get(k)) != str(scope.get(k))]
    if bad:
        raise ChangeRefused(f"request does not match the scope approved in {co_id}: " + "; ".join(bad))
    return co


def change_request_for(change_id: str) -> dict:
    """The three showcase change requests (C1-C3), derived from their change orders."""
    cos = state.change_orders()
    if change_id == "C1":
        sc = cos["CO-0001"]["scope"]
        return {"change_id": "C1", "change_order": "CO-0001", "type": "symbol_version_change",
                "title": cos["CO-0001"]["title"], "disposition": cos["CO-0001"].get("disposition_of_existing_stock"),
                "detail": {k: sc[k] for k in ("market", "symbol", "from_pack", "to_pack")}}
    if change_id == "C2":
        co = cos["CO-0002"]
        sc = co["scope"]
        return {"change_id": "C2", "change_order": "CO-0002", "type": "master_data_change", "title": co["title"],
                "detail": {"system": sc["system"], "field": sc["field"], "skus": sc["skus"], "from": sc["from"],
                           "to": sc["to"], "effective_from_mfg_date": co["effectivity"]["from"]}}
    if change_id == "C3":
        co = cos["CO-0003"]
        job = C.load_yaml(C.DATA / "demo_translations" / f"{co['scope']['translation_job']}_corrected.yaml")
        ph = job["phrases"]["PH-WARN-RBP"]
        return {"change_id": "C3", "change_order": "CO-0003", "type": "phrase_change", "title": co["title"],
                "disposition": co.get("disposition_of_existing_stock"),
                "detail": {"phrase_id": "PH-WARN-RBP", "to_version": ph["version"],
                           "text": {"en": ph["source"], **ph["target"]}, "translation_job": job["job"]}}
    raise KeyError(change_id)


# ----------------------------------------------------------------------------- worker jobs
def _redline_job(args) -> dict:
    cid, vid, a, b, labels, sub = args
    out = CHANGES_OUT / cid / "redline"
    out.mkdir(parents=True, exist_ok=True)
    res = redline.compare(a[0], a[1], b[0], b[1], out_png=out / f"{vid}.png", out_json=out / f"{vid}.json",
                          title=f"Redline — {vid}", subtitle=sub, labels=labels)
    return {"variant_id": vid, "changes": len(res["changes"]),
            "kinds": sorted({k for ch in res["changes"] for k in ch["kinds"]}),
            "items": [i for ch in res["changes"] for i in ch["items"]],
            "png": os.path.relpath(out / f"{vid}.png", C.ROOT).replace("\\", "/")}


def _reverify_job(args) -> dict:
    """Re-verify an already released version under the NEW active state (no files, no ledger)."""
    vid, ver = args
    d = C.label_dir(vid)
    lot = masterdata.load().skus[C.split_variant(vid)[0]].lot
    rep = verify.verify(d / f"{ver}.pdf", d / f"{ver}.png", variant_hint=vid, batch_hint=lot)
    return {"variant_id": vid, "version": ver, "verdict": rep["verdict"], "verdict_note": rep.get("verdict_note"),
            "failed": [(r["id"], r.get("basis"), r["message"][:200]) for r in rep["checks"] if r["status"] == "fail"]}


def _c2_job(args) -> dict:
    """Shelf-life change for one variant: print proofs before/after for the first lot made on/after
    the effectivity date; static-content check; blind verification of both under the new data."""
    vid, ver, ov_before, ov_after, eff, out_dir = args
    t0 = time.perf_counter()
    mb, ma = masterdata.load(ov_before), masterdata.load(ov_after)
    eb, ea = RuleEngine(mb), RuleEngine(ma)
    sku = C.split_variant(vid)[0]
    lots = [lt for lt in ma.lots(sku, "PLANNED") if ma.batches[lt]["mfg_date"] >= eff]
    if not lots:
        raise ChangeRefused(f"{sku}: no planned ERP batch on/after {eff} — nothing to regenerate yet")
    lot = lots[0]
    sb, sa = build_spec(vid, ver, md=mb, engine=eb, lot=lot), build_spec(vid, ver, md=ma, engine=ea, lot=lot)
    pdf_b, png_b, _ = render_spec(sb)
    pdf_a, png_a, _ = render_spec(sa)
    t1 = time.perf_counter()
    d = Path(out_dir) / vid
    d.mkdir(parents=True, exist_ok=True)
    paths = {}
    for tag, pdf, png in (("before", pdf_b, png_b), ("after", pdf_a, png_a)):
        paths[tag] = (d / f"{lot}_{tag}.pdf", d / f"{lot}_{tag}.png")
        paths[tag][0].write_bytes(pdf)
        paths[tag][1].write_bytes(png)
    rep_a = verify.verify_bytes(pdf_a, png_a, variant_hint=vid, batch_hint=lot, md=ma,
                                annotate_to=d / f"{lot}_after_verify.png")
    rep_b = verify.verify_bytes(pdf_b, png_b, variant_hint=vid, batch_hint=lot, md=ma)
    t2 = time.perf_counter()
    cur = ma.skus[sku].lot                     # a lot made BEFORE the effectivity date: must be unchanged
    same_cur = (C.sha256_obj(build_spec(vid, ver, md=mb, engine=eb, lot=cur)) ==
                C.sha256_obj(build_spec(vid, ver, md=ma, engine=ea, lot=cur)))
    rl = _redline_job(("C2", vid, paths["before"], paths["after"],
                       (f"{ver} print proof · lot {lot} · 36-month rule (before)",
                        f"{ver} print proof · lot {lot} · 60-month rule (after)"),
                       f"change C2 / CO-0002 — shelf life 36 -> 60 months for lots made on/after {eff}; "
                       "no artwork change"))
    t3 = time.perf_counter()
    return {"variant_id": vid, "label_version": ver, "lot": lot, "mfg_date": ma.batches[lot]["mfg_date"],
            "expiry_before": sb["batch"]["expiry_date"], "expiry_after": sa["batch"]["expiry_date"],
            "static_content_unchanged": static_content_hash(sb) == static_content_hash(sa),
            "pre_effectivity_lot_unchanged": same_cur, "verdict_after": rep_a["verdict"],
            "stale_proof_verdict": rep_b["verdict"],
            "stale_proof_failed": sorted({r["id"] for r in rep_b["checks"] if r["status"] == "fail"}),
            "report_after_sha256": C.sha256_obj(rep_a), "redline": rl,
            "s": {"compile": round(t1 - t0, 3), "verify": round(t2 - t1, 3), "redline": round(t3 - t2, 3)}}


# ----------------------------------------------------------------------------- implementation
def _log_impact(cr: dict, imp: dict) -> None:
    ledger.append("impact_assessed", {
        "change_id": cr["change_id"], "change_order": cr.get("change_order"), "type": cr["type"],
        "graph_query": imp["graph_query"], "variant_count": imp["variant_count"], "by_market": imp["by_market"],
        "by_pack_level": imp["by_pack_level"], "languages": imp["languages"], "element_count": imp["element_count"],
        "artwork_change": imp["artwork_change"], "udi_di_change": imp["udi_di_change"],
        "stock": imp["stock"], "actions": [a["id"] for a in imp["actions"] if a["required"]]},
        actor={"type": "agent", "id": "Impact agent"})


def _count(it) -> dict:
    out: dict[str, int] = {}
    for x in it:
        out[x] = out.get(x, 0) + 1
    return dict(sorted(out.items()))


def _recompile(cr: dict, variants: list[str], workers: int | None, t: _Timer) -> tuple[dict, dict, dict]:
    """New label version per affected variant: compile -> verify (ledger events via pipeline/verify)."""
    prev = {v: state.latest_version(v) for v in variants}
    new = {v: state.next_version(v) for v in variants}
    groups: dict[str, list[str]] = {}
    for v in variants:
        groups.setdefault(new[v], []).append(v)
    reason = f"{cr['change_id']} / {cr.get('change_order')}: {cr.get('title')}"
    comp, ver = [], []
    for version, vs in sorted(groups.items()):
        comp += pipeline.compile_all(vs, version, workers=workers, reason=reason)["results"]
    t.lap("compile")
    for version, vs in sorted(groups.items()):
        try:
            ver += verify.verify_all(vs, version, workers=workers)["results"]
        except Exception as exc:     # verify.py's own pool (frozen): name a worker error it could not send back
            readable = pipeline.unmask(exc, f"verify {version}")
            if readable is exc:
                raise
            raise readable from exc
    t.lap("verify")
    return prev, new, {"compiled": len(comp), "verdicts": _count(r["verdict"] for r in ver),
                       "min_layout_scale": min(r["layout_scale"] for r in comp),
                       "min_font_pt": min(r["min_font_pt"] for r in comp)}


def awaiting_release() -> dict[str, set[str]]:
    """Label versions per variant that an implemented change made and RA + QA have not released yet (gate 3 open).
    Any other existing version is released: the baseline v1 by its release records, a change's versions with it."""
    out: dict[str, set[str]] = {}
    for rec in state.changes().values():
        if str(rec.get("status", "")).startswith("approved"):
            continue
        for vid, vs in ((rec.get("result") or {}).get("versions") or {}).items():
            if len(vs) > 1 and vs[1]:
                out.setdefault(vid, set()).add(str(vs[1]))
    return out


def _artwork_change(cr: dict, imp: dict, workers: int | None, t: _Timer) -> dict:
    variants = imp["variants"]
    waiting = awaiting_release()          # read before this change is saved: its own new versions are not in it
    prev, new, rec = _recompile(cr, variants, workers, t)
    old = _pmap(_reverify_job, [(v, prev[v]) for v in variants], workers)
    t.lap("reverify_released")

    def was(v: str) -> str:               # the previous version as it stands now: released or still awaiting release
        return "awaiting release" if prev[v] in waiting.get(v, set()) else "released"
    jobs = [(cr["change_id"], v, (C.label_dir(v) / f"{prev[v]}.pdf", C.label_dir(v) / f"{prev[v]}.png"),
             (C.label_dir(v) / f"{new[v]}.pdf", C.label_dir(v) / f"{new[v]}.png"),
             (f"{prev[v]} · {was(v)}", f"{new[v]} · proposed"),
             f"change {cr['change_id']} / {cr.get('change_order')} — {cr.get('title')}") for v in variants]
    reds = _pmap(_redline_job, jobs, workers)
    t.lap("redline")
    ledger.append("redline", {"change_id": cr["change_id"], "variants": len(reds),
                              "changes_per_label": _count(r["changes"] for r in reds),
                              "change_kinds": _count(k for r in reds for k in r["kinds"])},
                  actor={"type": "agent", "id": "Verify agent (redline)"})
    return {**rec, "versions": {v: [prev[v], new[v]] for v in variants},
            "released_versions_reverified": {"count": len(old), "verdicts": _count(o["verdict"] for o in old),
                                             "examples": old[:3]},
            "redlines": reds}


def _apply_state(cr: dict) -> None:
    typ, d = cr["type"], cr["detail"]
    if typ == "symbol_version_change":
        cfg = state.active()
        cfg["symbol_pack"][d["market"]] = d["to_pack"]
        cfg.setdefault("adopted_by", {})[f"symbol_pack.{d['market']}"] = cr.get("change_order")
        state.write_active(cfg)
    elif typ == "master_data_change":
        def upd(ov):
            lst = [c for c in ov.get("shelf_life_changes", []) if c.get("change_order") != cr.get("change_order")]
            lst.append({"skus": d["skus"], "from_mfg_date": d["effective_from_mfg_date"], "months": int(d["to"]),
                        "change_order": cr.get("change_order")})
            ov["shelf_life_changes"] = lst
        state.update_overrides(upd)
    elif typ == "phrase_change":
        def upd(ov):        # approval bound to the approved text (sha256 per language, also in the ledger)
            ov.setdefault("phrases", {})[d["phrase_id"]] = {
                "version": d["to_version"], "text": d["text"], "change_order": cr.get("change_order"),
                "text_sha256": {lg: C.sha256_text(t) for lg, t in d["text"].items()}}
        state.update_overrides(upd)


def implement(cr: dict, workers: int | None = None, source: str = "manual", provenance: dict | None = None,
              approve: bool = False) -> dict:
    """Implement one approved change end to end; returns the change record (also saved to out/)."""
    t = _Timer()
    co = check_change_order(cr)
    if cr["change_id"] in state.changes():
        raise ChangeRefused(f"{cr['change_id']} is already implemented (run demo-reset to start again)")
    typ = cr["type"]
    if typ == "master_data_change" and cr["detail"]["field"] != "shelf_life_months":
        raise ChangeRefused("this PoC implements effectivity-dated shelf-life changes; other ERP fields: impact only")
    if typ == "rule_change":
        raise ChangeRefused("rule-pack changes are released as new rule-pack versions (Reg-Watch), not implemented here")
    tqa = None
    if typ == "phrase_change":
        from . import translate_qa
        d = cr["detail"]
        job = {"job": d.get("translation_job", "inline"), "target_langs": [lg for lg in d["text"] if lg != "en"],
               "phrases": {d["phrase_id"]: {"source": d["text"]["en"], "slot": "lang_row",
                                            "target": {k: v for k, v in d["text"].items() if k != "en"}}}}
        tqa = translate_qa.run_job(job)
        if tqa["errors"]:
            n_err = tqa["errors"]
            raise ChangeRefused(f"Translation QA found {n_err} {'error' if n_err == 1 else 'errors'} — fix them before "
                                "linguist approval")
    ledger.append("change_proposed", {"change_id": cr["change_id"], "change_order": cr.get("change_order"),
                                      "type": typ, "title": cr.get("title"), "detail": cr.get("detail"),
                                      "source": source, "llm": provenance},
                  actor={"type": "agent", "id": f"{source} → LabelTwin"})
    if tqa is not None:
        ledger.append("translation_qa", {"change_id": cr["change_id"], "job": tqa["job"], "verdict": tqa["verdict"],
                                         "errors": tqa["errors"], "warnings": tqa["warnings"]},
                      actor={"type": "agent", "id": "Translate agent (QA rules)"})
    t.lap("checks")
    G = graph.build()
    imp = impact.assess(cr, G=G)
    _log_impact(cr, imp)
    t.lap("impact")
    if typ == "phrase_change":
        for lg in sorted(cr["detail"]["text"]):
            if lg != "en":
                ledger.append("approved", {"object": f"phrase {cr['detail']['phrase_id']} v{cr['detail']['to_version']} "
                                                     f"[{lg}]", "change_id": cr["change_id"],
                                           "text_sha256": C.sha256_text(cr["detail"]["text"][lg]),
                                           "translation_job": cr["detail"].get("translation_job"),
                                           "translation_qa": "PASS", "decision": "approved",
                                           "note": "demo: simulated linguist approval"},
                              actor=ledger.e_signature(f"Linguist {lg.upper()} (simulated)", "Linguist",
                                                       "Approved — translation"))
    ov_before = masterdata.load_overrides()
    _apply_state(cr)
    t.lap("state")
    if typ == "master_data_change":
        res = _shelf_life(cr, imp, ov_before, workers, t)
    else:
        res = _artwork_change(cr, imp, workers, t)
    G = graph.build()
    graph.save(G)
    t.lap("graph")
    record = {"change_id": cr["change_id"], "change_order": cr.get("change_order"), "type": typ,
              "title": cr.get("title"), "source": source, "llm": provenance, "co_status": co.get("status"),
              "translation_qa": None if tqa is None else {k: tqa[k] for k in ("job", "verdict", "errors", "warnings")},
              "impact": {k: v for k, v in imp.items() if k != "elements"}, "result": res,
              "timing_s": t.result(), "status": "implemented — awaiting release (RA + QA e-signatures)"}
    ledger.append("change_implemented", {"change_id": cr["change_id"], "change_order": cr.get("change_order"),
                                         "variants": imp["variant_count"], "timing_s": record["timing_s"]},
                  actor={"type": "agent", "id": "LabelTwin orchestrator"})
    state.save_change(cr["change_id"], record)
    C.write_json(CHANGES_OUT / cr["change_id"] / "summary.json", record)
    if approve:
        record = approve_change(cr["change_id"])
    return record


def _shelf_life(cr: dict, imp: dict, ov_before: dict, workers: int | None, t: _Timer) -> dict:
    d = cr["detail"]
    ov_after = masterdata.load_overrides()
    out_dir = CHANGES_OUT / cr["change_id"] / "proofs"
    jobs = [(v, state.latest_version(v), ov_before, ov_after, d["effective_from_mfg_date"], str(out_dir))
            for v in imp["variants"]]
    rows = _pmap(_c2_job, jobs, workers)
    t.lap("proofs_verify_redline")
    for r in rows:
        ledger.append("verify", {"variant_id": r["variant_id"], "version": r["label_version"],
                                 "artifact": f"print proof lot {r['lot']}", "verdict": r["verdict_after"],
                                 "report_sha256": r["report_after_sha256"], "change_id": cr["change_id"]},
                      actor={"type": "agent", "id": "Verify agent (blind)"})
    planned = masterdata.load(ov_after)
    after_eff = [lt for lt, b in planned.batches.items() if b["status"] == "PLANNED"
                 and b["mfg_date"] >= d["effective_from_mfg_date"]]
    n_static = sum(r["static_content_unchanged"] for r in rows)
    return {"artwork_versions_created": 0, "proofs": len(rows), "static_content_unchanged": n_static,
            "pre_effectivity_lots_unchanged": sum(r["pre_effectivity_lot_unchanged"] for r in rows),
            "verdicts_after": _count(r["verdict_after"] for r in rows),
            "stale_36_month_proofs_blocked": sum(r["stale_proof_verdict"] == "FAIL" for r in rows),
            "planned_batches_after_effectivity": len(after_eff),
            "outcome": (f"No template/artwork change (static content identical for {n_static}/{len(rows)} variants). "
                        f"Use-by date and GS1 AI (17) recomputed for lots manufactured on or after "
                        f"{d['effective_from_mfg_date']} ({len(after_eff)} planned batches); earlier lots keep "
                        f"{d['from']} months. All {len(rows)} affected variants re-verified."),
            "examples": [{k: r[k] for k in ("variant_id", "lot", "mfg_date", "expiry_before", "expiry_after")}
                         for r in rows[:3]],
            "per_variant_s": {k: round(sum(r["s"][k] for r in rows) / len(rows), 3)
                              for k in ("compile", "verify", "redline")},
            "redlines": [r["redline"] for r in rows], "rows": rows}


def approve_change(change_id: str, signers: list[tuple[str, str, str]] | None = None) -> dict:
    """Simulated e-signatures (RA, then QA; not Part 11 compliant) on the new label versions, then release."""
    rec = state.changes().get(change_id)
    if rec is None:
        raise ChangeRefused(f"{change_id} is not implemented yet — nothing to approve")
    if rec["status"].startswith("approved"):
        raise ChangeRefused(f"{change_id} is already approved and released")
    signers = signers or [("RA reviewer (simulated)", "Regulatory Affairs", "Approved — regulatory content"),
                          ("QA reviewer (simulated)", "Quality Assurance", "Approved for release")]
    res = rec["result"]
    if rec["type"] == "master_data_change":
        variants = [r["variant_id"] for r in res["rows"]]
        hashes = {r["variant_id"]: r["report_after_sha256"] for r in res["rows"]}
        version = "print proofs (variable data)"
    else:
        variants = sorted(res["versions"])
        hashes, versions = {}, {}
        for v in variants:
            ver = versions[v] = res["versions"][v][1]
            hashes[v] = C.read_json(C.label_dir(v) / "label_bom.json")["versions"][ver]["artifacts"]["pdf_sha256"]
            if C.sha256_file(C.label_dir(v) / f"{ver}.pdf") != hashes[v]:
                raise ChangeRefused(f"{v} {ver}: the PDF on disk differs from its Label-BOM — not signed")
        version = "new label versions"
    for user, role, meaning in signers:
        ledger.append("approved", {"variants": variants, "version": version, "change_id": change_id,
                                   "change_order": rec["change_order"], "artifact_sha256": hashes,
                                   "artifact_kind": "label PDF" if rec["type"] != "master_data_change"
                                   else "verify report of the print proof",
                                   **({"versions": versions} if rec["type"] != "master_data_change" else {}),
                                   "decision": "approved", "note": "demo: simulated e-signature"},
                      actor=ledger.e_signature(user, role, meaning))
    ledger.append("released", {"variants": variants, "change_id": change_id, "change_order": rec["change_order"],
                               "note": "released after RA + QA e-signatures (simulated)"})
    rec["status"] = "approved and released (simulated e-signatures)"
    state.save_change(change_id, rec)
    C.write_json(CHANGES_OUT / change_id / "summary.json", rec)
    graph.save(graph.build())
    return rec
