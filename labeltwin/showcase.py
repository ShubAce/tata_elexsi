"""Showcase run - the Stage-2 story end to end, with measured machine times.

1. demo-reset (baseline v1, EU symbol pack ISO 15223-1:2021 -> EC REP)
2. Reg-Watch: three notices -> validated deltas (LLM provider recorded); RA approves RW-001 -> CO-0001
3. C1 (symbol version): exactly the 15 EU variants recompiled as v2, verified, redlined
4. Prompt-to-Label: a request WITHOUT a change order is refused (and why); "Implement approved change
   CO-0002: extend shelf life from 36 to 60 months" is accepted -> C2 (no artwork change; use-by date
   and AI (17) recomputed for lots made on/after the effectivity date; 45 variants re-verified)
5. Translation QA: vendor return with seeded issues (blocked) vs linguist-corrected file (pass)
6. C3 (phrase update CO-0003): 15 box labels in 6 languages recompiled, verified, redlined
7. GenAI phrase drafting: new warning PENDING -> preview refused -> RA approves EN -> US preview
   compiles -> linguists approve DE/FR/IT/ES/JA -> JP preview compiles; EU preview refused (layout)
8. demo upload asset; ledger chain verification; results merged into out/eval/summary.json

Every run is appended to ``out/eval/showcase_runs.jsonl`` (never wiped) with a fingerprint of the code and
data. Machine times vary by +/- 40 % between runs on the team laptop, so the summary reports, per change,
the MEDIAN and the range of all logged runs with the current fingerprint (:func:`timing_stats`).
"""
from __future__ import annotations

import json
import statistics
import time

from . import config as C
from . import ledger

RUNS = C.OUT / "eval" / "showcase_runs.jsonl"


def fingerprint() -> str:
    """sha256 over the engine sources and the data that drive the showcase (code + rules + data)."""
    files = sorted(list((C.ROOT / "labeltwin").rglob("*.py")) + list(C.RULES.glob("*.yaml")) +
                   list(C.TEMPLATES.glob("*.yaml")) + list(C.PHRASES.glob("*.yaml")) + list(C.DATA.rglob("*.*")))
    return C.sha256_obj({str(f.relative_to(C.ROOT)).replace("\\", "/"): C.sha256_file(f) for f in files
                         if "__pycache__" not in f.parts and "demo_uploads" not in f.parts})


def logged_runs() -> list[dict]:
    if not RUNS.exists():
        return []
    return [json.loads(ln) for ln in RUNS.read_text(encoding="utf-8").splitlines() if ln.strip()]


def timing_stats(fp: str | None = None) -> dict:
    """Median and range of the C1-C3 machine times over all logged runs with fingerprint ``fp`` (default:
    the latest run's fingerprint)."""
    runs = logged_runs()
    if not runs:
        return {}
    fp = fp or runs[-1]["fingerprint"]
    rs = [r for r in runs if r["fingerprint"] == fp]
    out = {"runs": len(rs), "fingerprint": fp[:16], "measured": [r["measured_on"] for r in rs]}
    for k in ("C1", "C2", "C3", "total_wall_s", "demo_reset_s"):
        vals = [r[k] for r in rs if r.get(k) is not None]
        if vals:
            out[k] = {"median": round(statistics.median(vals), 1), "min": min(vals), "max": max(vals), "values": vals}
    for k in ("regwatch_llm_s", "prompt_llm_s", "draft_llm_s"):
        vals = [v for r in rs for v in (r.get(k) or [])]
        if vals:
            out[k] = {"median": round(statistics.median(vals), 1), "min": min(vals), "max": max(vals)}
    return out


def _t(fn, *a, **k):
    t0 = time.perf_counter()
    r = fn(*a, **k)
    return r, round(time.perf_counter() - t0, 2)


def merge_into_eval_summary(S: dict | None = None) -> bool:
    """Store the measured C1-C3 machine times (and LLM provenance) in out/eval/summary.json."""
    ev, sc = C.OUT / "eval" / "summary.json", C.OUT / "eval" / "showcase_changes.json"
    if S is None and sc.exists():
        S = C.read_json(sc)
    if not S or not ev.exists():
        return False
    summ = C.read_json(ev)
    llm_steps = [s for s in S["genai_phrase"]["steps"] if s.get("provider")]
    summ["showcase_changes"] = {k: S[k] for k in ("C1", "C2", "C3")} | {
        "regwatch": S["regwatch"], "prompt_refused": S["prompt_refused"], "translation_qa": S["translation_qa"],
        "genai_phrase": {"phrase_id": S["genai_phrase"]["phrase_id"],
                         "provider": llm_steps[0]["provider"] if llm_steps else None,
                         "llm_latency_s": llm_steps[0].get("llm_latency_s") if llm_steps else None,
                         "steps": [{k: s.get(k) for k in ("step", "compiled", "blocked_by", "verdict")}
                                   for s in S["genai_phrase"]["steps"]]},
        "ledger": S["ledger"], "total_wall_s": S["total_wall_s"], "measured_on": S.get("measured_on"),
        "timing_stats": timing_stats()}
    C.write_json(ev, summ)
    return True


def _log_run(S: dict) -> None:
    row = {"measured_on": S["measured_on"], "fingerprint": fingerprint(), "provider": S["provider_requested"],
           "C1": S["C1"]["machine_time_s"]["total"], "C2": S["C2"]["machine_time_s"]["total"],
           "C3": S["C3"]["machine_time_s"]["total"], "total_wall_s": S["total_wall_s"],
           "demo_reset_s": S.get("demo_reset_s"),
           "regwatch_llm_s": [r["llm_latency_s"] for r in S["regwatch"] if r["provider"] != "rules"],
           "prompt_llm_s": [x for x in (S["prompt_refused"].get("llm_latency_s"), S["C2"].get("llm_latency_s"))
                            if x is not None],
           "draft_llm_s": [s_["llm_latency_s"] for s_ in S["genai_phrase"]["steps"] if s_.get("llm_latency_s")],
           "steps": {c: S[c]["machine_time_s"] for c in ("C1", "C2", "C3")}}
    RUNS.parent.mkdir(parents=True, exist_ok=True)
    with open(RUNS, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _change_brief(rec: dict) -> dict:
    res = rec["result"]
    out = {"change_id": rec["change_id"], "change_order": rec["change_order"], "type": rec["type"],
           "affected_variants": rec["impact"]["variant_count"], "by_market": rec["impact"]["by_market"],
           "by_pack_level": rec["impact"]["by_pack_level"], "languages": rec["impact"]["languages"],
           "machine_time_s": rec["timing_s"], "status": rec["status"],
           "stock": rec["impact"]["stock"], "actions_required": [a["id"] for a in rec["impact"]["actions"] if a["required"]]}
    if rec["type"] == "master_data_change":
        out.update({k: res[k] for k in ("outcome", "static_content_unchanged", "pre_effectivity_lots_unchanged",
                                         "verdicts_after", "stale_36_month_proofs_blocked",
                                         "planned_batches_after_effectivity", "examples", "per_variant_s")})
    else:
        out.update({"new_versions_verdicts": res["verdicts"], "min_layout_scale": res["min_layout_scale"],
                    "released_versions_reverified": res["released_versions_reverified"]["verdicts"],
                    "redline_changes_per_label": sorted({r["changes"] for r in res["redlines"]}),
                    "redline_change_kinds": sorted({k for r in res["redlines"] for k in r["kinds"]}),
                    "example_redline": res["redlines"][0]["png"]})
    return out


def cmd_showcase(args) -> int:
    from . import authoring, changes, demo_assets, prompt, regwatch, translate_qa
    from .cli import cmd_demo_reset
    t0 = time.perf_counter()
    S: dict = {"provider_requested": args.provider or "default (llm-probe recommendation)"}
    if not args.no_reset:
        class _A:
            workers = args.workers
        _, S["demo_reset_s"] = _t(cmd_demo_reset, _A())
    # 2-3 Reg-Watch -> C1
    S["regwatch"] = []
    for n in regwatch.list_notices():
        r, dt_ = _t(regwatch.process, n["id"], args.provider)
        S["regwatch"].append({"notice": n["id"], "change_type": r["delta"]["change_type"],
                              "label_content_impact": r["delta"]["label_content_impact"], "proposal": r["proposal"],
                              "provider": r["llm"]["provider"], "llm_latency_s": r["llm"]["latency_s"],
                              "fallback_reason": r["llm"]["fallback_reason"], "wall_s": dt_})
        print(f"Reg-Watch {n['id']}: {r['delta']['change_type']} [{r['llm']['provider']} {r['llm']['latency_s']} s]")
    regwatch.approve("RW-001")
    c1, _ = _t(regwatch.implement, "RW-001", args.workers, args.approve)
    S["C1"] = _change_brief(c1)
    print(f"C1: {S['C1']['affected_variants']} variants {S['C1']['by_market']} -> {S['C1']['new_versions_verdicts']} "
          f"in {S['C1']['machine_time_s']['total']} s")
    # 4 prompt -> C2
    refused = prompt.run("Extend the shelf life of the PTCA balloon catheter to 60 months", provider=args.provider)
    S["prompt_refused"] = {"prompt": refused["prompt"], "accepted": refused["accepted"], "reason": refused["reason"],
                           "provider": refused["llm"]["provider"], "llm_latency_s": refused["llm"]["latency_s"]}
    p2 = prompt.run("Implement approved change CO-0002: extend shelf life from 36 to 60 months",
                    provider=args.provider, apply=True, workers=args.workers)
    if args.approve:
        changes.approve_change("C2")
    c2 = changes.CHANGES_OUT / "C2" / "summary.json"
    S["C2"] = _change_brief(C.read_json(c2)) | {"prompt": p2["prompt"], "parsed_by": p2["llm"]["provider"],
                                                "llm_latency_s": p2["llm"]["latency_s"],
                                                "fallback_reason": p2["llm"]["fallback_reason"]}
    print(f"C2: {S['C2']['outcome']}")
    # 5 Translation QA
    S["translation_qa"] = {}
    for tag, fn in (("vendor_return", "TJ-2026-031_returned.yaml"), ("linguist_corrected", "TJ-2026-031_corrected.yaml")):
        r = translate_qa.run_file(C.DATA / "demo_translations" / fn)
        ledger.append("translation_qa", {"job": r["job"], "file": r["file"], "verdict": r["verdict"],
                                         "errors": r["errors"], "by_check": r["by_check"]},
                      actor={"type": "agent", "id": "Translate agent (QA rules)"})
        S["translation_qa"][tag] = {k: r[k] for k in ("file", "verdict", "errors", "warnings", "by_check",
                                                       "languages_with_errors", "machine_ms")}
    # 6 C3
    c3 = changes.implement(changes.change_request_for("C3"), workers=args.workers, source="QMS CO-0003 (CAPA-0007)",
                           approve=args.approve)
    S["C3"] = _change_brief(c3)
    print(f"C3: {S['C3']['affected_variants']} variants, languages {S['C3']['languages']} -> "
          f"{S['C3']['new_versions_verdicts']} in {S['C3']['machine_time_s']['total']} s")
    # 7 GenAI phrase drafting
    dr = authoring.draft("Add a warning not to use the catheter with power injectors.", provider=args.provider)
    pid = dr["phrase_id"]
    steps = [{"step": "drafted", "provider": dr["llm"]["provider"], "llm_latency_s": dr["llm"]["latency_s"],
              "fallback_reason": dr["llm"]["fallback_reason"], "text": dr["text"], "status": dr["status"]}]
    steps.append({"step": "preview US box before approval", **authoring.preview(pid, "MTC-PB-3015_US_BOX")})
    authoring.approve_source(pid)
    steps.append({"step": "preview US box after RA approval of EN", **authoring.preview(pid, "MTC-PB-3015_US_BOX")})
    steps.append({"step": "preview JP box before linguist approval", **authoring.preview(pid, "MTC-PB-3015_JP_BOX")})
    for lg in ("de", "fr", "it", "es", "ja"):
        try:
            authoring.approve_translation(pid, lg)
        except PermissionError as exc:
            steps.append({"step": f"linguist approval {lg} refused", "reason": str(exc)})
    steps.append({"step": "preview JP box after linguist approval", **authoring.preview(pid, "MTC-PB-3015_JP_BOX")})
    steps.append({"step": "preview EU box (5 languages)", **authoring.preview(pid, "MTC-PB-3015_EU_BOX")})
    S["genai_phrase"] = {"phrase_id": pid, "steps": steps}
    print(f"GenAI phrase {pid}: " + " | ".join(f"{s['step']}: {s.get('compiled', s.get('status', ''))}" for s in steps))
    # 8 assets + ledger
    S["demo_upload"] = demo_assets.make_defective_eu_label()
    chain = ledger.verify_chain()
    S["ledger"] = {"intact": chain["ok"], "records": chain["count"], "head": chain["head"]}
    S["total_wall_s"] = round(time.perf_counter() - t0, 1)
    S["measured_on"] = C.utc_now()
    _log_run(S)
    S["timing_stats"] = timing_stats()
    C.write_json(C.REPORTS_OUT / "showcase_summary.json", S)
    C.write_json(C.OUT / "eval" / "showcase_changes.json", S)       # survives demo-reset (out/eval is kept)
    merge_into_eval_summary(S)
    print(f"showcase done in {S['total_wall_s']} s; ledger {'INTACT' if chain['ok'] else 'BROKEN'} "
          f"({chain['count']} records) -> {C.REPORTS_OUT / 'showcase_summary.json'}")
    return 0
