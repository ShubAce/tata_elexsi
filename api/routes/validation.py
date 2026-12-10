"""Validation page (read-only): seeded-defect evaluation of the blind Verify agent, read from ``out/eval/``.

GET /api/validation/summary         go-live gate (label + artwork level), pooled evidence with exact one-sided 95 %
                                    Clopper-Pearson bounds, per-class rows as numbers, validity caveats, the two
                                    independent QA adversarial sets (before / after their fixes), throughput with the
                                    scale projection, protocol and the run log
GET /api/validation/classes/{id}    one seeded-defect class (D01 ... H02) or CLEAN: the verifier's annotated proof of
                                    its example case, the seeded mutation, expected vs failing checks, how the cases
                                    spread over markets and pack levels, which checks fired over all cases
GET /api/validation/showcase        measured machine time of the showcase changes C1-C3 (median, range, steps) and
                                    the timings of this demo session's own changes

Nothing here writes engine state (no jobs). Every number comes from the evaluation files; bounds are passed on
unrounded - the browser rounds lower bounds down and upper bounds up.
"""
from __future__ import annotations

import functools
import json
import re
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException

from labeltwin import config as C
from labeltwin import llm, state
from labeltwin.eval import stats

from .. import core

router = APIRouter(prefix="/api/validation", tags=["validation"])

NO_EVAL = "No evaluation results in out/eval/ - run `python -m labeltwin eval` (about 4 minutes)."

GROUPS = (  # (key in summary.json, key for the UI, label, gated by the go-live gate)
    ("critical_main", "critical", "Critical", True),
    ("major", "major", "Major / company policy", False),
    ("holdout", "holdout", "Hold-out", False),
    ("all_defects", "all", "All seeded defects", False),
)

# short headings for the validity caveats (matched on how each caveat starts; fallback = its first clause)
CAVEAT_TITLES = (
    ("in-distribution", "In-distribution test only"),
    ("symbol recognition", "Symbol templates from the same library"),
    ("defects are injected", "One simulated defect per label"),
    ("the verifier receives", "The verifier receives the job ticket"),
    ("pooled critical recall", "Pooled recall depends on the class mix"),
    ("labels are clustered", "Labels are clustered, not independent"),
    ("hold-out classes", "Hold-out classes reuse check families"),
    ("protocol", "Every run logged, fresh seed for the final run"),
    ("two independent qa", "Both QA sets are regression sets now"),
)

STEP_LABELS = {
    "compile": "Compile", "verify": "Verify", "reverify_released": "Re-verify released v1", "redline": "Redline",
    "proofs_verify_redline": "Proofs + verify + redline", "graph": "Graph rebuild", "checks": "Checks",
    "impact": "Impact", "state": "State",
}
TYPE_LABELS = {"symbol_version_change": "Symbol version change", "master_data_change": "Master-data change",
               "phrase_change": "Phrase change"}
# the language steps of the showcase (model call only): key in the timing files, label, what the model does
LANG_STEPS = (("regwatch_llm_s", "Reg-Watch rule delta", "reads a regulatory notice into a rule delta"),
              ("prompt_llm_s", "Prompt interpretation", "turns a request into a change request"),
              ("draft_llm_s", "GenAI warning draft", "drafts a warning in 6 languages"))
# how the Studio names the provider that answered (Gemini is a cloud service, Gemma 4 runs on this laptop)
LANG_PROVIDER = {"gemini": "Gemini API (cloud)", "ollama": "local Gemma 4", "rules": "rules engine"}


# ----------------------------------------------------------------------------- helpers
def _eval_dir() -> Path:
    return core.eval_paths()[0].parent


def _i(v: Any) -> int | None:
    try:
        return None if v in (None, "") else int(float(v))
    except (TypeError, ValueError):
        return None


def _f(v: Any) -> float | None:
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    with open(path, encoding="utf-8") as fh:
        for ln in fh:
            ln = ln.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    continue
    return out


def _sentence(text: str) -> str:
    """Sentence case for display: the hold-out titles start lower-case once their prefix is removed."""
    return text[:1].upper() + text[1:] if text else text


def _caveat_title(text: str, i: int) -> str:
    low = text.strip().lower()
    for start, title in CAVEAT_TITLES:
        if low.startswith(start):
            return title
    head = text.split(":")[0].split(". ")[0].strip()
    return head if len(head) <= 60 else head[:57].rsplit(" ", 1)[0] + " ..."


def _example_file(cls: str) -> Path | None:
    d = _eval_dir() / "examples"
    if not d.exists():
        return None
    hits = sorted(d.glob(f"{cls}_*.png"))
    return hits[0] if hits else None


def _variant_parts(vid: str) -> tuple[str, str, str]:
    try:
        return C.split_variant(vid)
    except Exception:  # noqa: BLE001 - an unexpected id must not break the page
        parts = vid.split("_")
        return ("_".join(parts[:-2]), parts[-2] if len(parts) > 2 else "", parts[-1] if parts else "")


# ----------------------------------------------------------------------------- per-class rows (CSV strings -> numbers)
def _class_rows(ev: dict) -> list[dict]:
    rows = core.per_class_rows()
    if rows is None:  # fall back to the summary's own per-class list
        rows = [{k: ("" if v is None else v) for k, v in r.items()} for r in ev.get("per_class", [])]
    out = []
    for r in rows:
        group = str(r.get("group", ""))
        if group not in ("main", "holdout"):
            continue
        cls = str(r.get("class", ""))
        title = str(r.get("title", ""))
        sev = str(r.get("severity", "")) or "critical"
        out.append({
            "id": cls,
            "title": _sentence(title.replace("HOLD-OUT: ", "")),
            "group": group,
            "severity": sev,
            "set": "holdout" if group == "holdout" else ("critical" if sev == "critical" else "major"),
            "markets": [m for m in str(r.get("markets", "")).split("+") if m],
            "n": _i(r.get("n")) or 0,
            "caught": _i(r.get("caught")) or 0,
            "blocked": _i(r.get("blocked")),
            "recall": _f(r.get("recall")),
            "lb": _f(r.get("lower_95_one_sided")),
            "misses": _i(r.get("n_misses")) or 0,
            "seed_failed": _i(r.get("seed_failed")) or 0,
            "extra_checks_per_caught": _f(r.get("extra_failing_checks_per_caught")),
            "example": _example_file(cls) is not None,
        })
    return out


# ----------------------------------------------------------------------------- QA adversarial sets
def _qa_set(key: str, label: str, qa: dict | None) -> dict | None:
    if not qa:
        return None
    bf = qa.get("before_fix") or {}
    not_blocked = set(bf.get("not_blocked") or [])
    n_types = qa.get("n_new_types", qa.get("n"))
    cases = []
    for c in qa.get("cases", []):
        cid = str(c.get("case", ""))
        if c.get("blocked") is None and c.get("control_pass") is not None:
            kind = "control"
        elif c.get("new_type") is False:
            kind = "task"
        else:
            kind = "type"
        cases.append({"id": cid, "variant": c.get("variant"), "defect": c.get("defect"), "kind": kind,
                      "verdict": c.get("verdict"), "failed": c.get("failed") or [], "blocked": c.get("blocked"),
                      "localised": c.get("localised"), "control_pass": c.get("control_pass"),
                      "blocked_before": (cid not in not_blocked) if kind == "type" else None})
    return {"key": key, "label": label, "title": qa.get("title"), "n_types": n_types,
            "blocked": qa.get("blocked"), "localised": qa.get("localised"), "control_pass": qa.get("control_pass"),
            "task_examples_blocked": qa.get("task_examples_blocked"),
            "before": {"n": bf.get("n", n_types), "blocked": bf.get("blocked"), "not_blocked": bf.get("not_blocked") or [],
                       "source": bf.get("source")},
            "wall_s": qa.get("wall_s"), "cases": cases}


# ----------------------------------------------------------------------------- throughput
def _throughput(tp: dict | None) -> dict | None:
    if not tp:
        return None
    pj = tp.get("projection") or {}
    variants = pj.get("variants") or 0
    prg = pj.get("range") or {}

    def rate(minutes):
        return round(minutes * 60 / variants, 6) if variants and minutes is not None else None

    return {
        "labels_1_worker": tp.get("labels_1_worker"), "labels_pool": tp.get("labels_pool"),
        "pool_workers": tp.get("pool_workers"), "repetitions": tp.get("repetitions", 1),
        "verify_s_per_label_1_worker": tp.get("verify_s_per_label_1_worker"),
        "compile_s_per_label_1_worker": tp.get("compile_s_per_label_1_worker"),
        "compile_by_market": [{"market": k, "s": v} for k, v in (tp.get("compile_s_per_label_1_worker_by_market") or {}).items()],
        "verify_wall_s_per_label_pool": tp.get("verify_wall_s_per_label_pool"),
        "compile_wall_s_per_label_pool": tp.get("compile_wall_s_per_label_pool"),
        "speedup_verify": tp.get("speedup_verify"), "speedup_compile": tp.get("speedup_compile"),
        "range": tp.get("range") or {},
        "verdicts_pool": tp.get("verify_verdicts_pool") or {},
        "projection": {
            "variants": variants, "workers": pj.get("workers"), "basis": pj.get("basis"),
            "reverify_minutes": pj.get("reverify_minutes"),
            "recompile_and_reverify_minutes": pj.get("recompile_and_reverify_minutes"),
            "range": {"reverify_minutes": prg.get("reverify_minutes"),
                      "recompile_and_reverify_minutes": prg.get("recompile_and_reverify_minutes")},
            # per-label wall time behind the median projection (slider: minutes = variants * rate / 60)
            "rate_reverify_s": rate(pj.get("reverify_minutes")),
            "rate_recompile_s": rate(pj.get("recompile_and_reverify_minutes")),
        },
    }


# ----------------------------------------------------------------------------- summary
@functools.lru_cache(maxsize=4)
def _summary(sig: str) -> dict:  # noqa: ARG001 - the signature is the cache key
    ev = core.eval_summary()
    if not ev:
        return {"available": False, "message": NO_EVAL}
    pr = ev.get("protocol") or {}
    gate = ev.get("gate") or {}
    art = ev.get("artwork_level") or {}
    clean = ev.get("clean") or {}
    acl = art.get("clean") or {}
    run = ev.get("run") or {}
    cases = ev.get("cases") or {}
    per_class_n = pr.get("per_class") or 90
    gate_recall, gate_fa = gate.get("critical_recall_lower_bound", 0.995), gate.get("false_alarm_upper_bound", 0.05)

    pooled = []
    for src, key, label, gated in GROUPS:
        g = ev.get(src)
        if not g or not g.get("n"):
            continue
        a = art.get(src) or {}
        pooled.append({"key": key, "label": label, "gated": gated, "classes": g.get("classes"),
                       "n": g["n"], "caught": g.get("caught"), "blocked": g.get("blocked"), "recall": g.get("recall"),
                       "lb": g.get("lower_95_one_sided"), "ci95": g.get("ci95_two_sided"),
                       "artwork": ({"n_units": a.get("n_units"), "caught_units": a.get("caught_units"),
                                    "cases": a.get("cases"), "lb": a.get("lower_95_one_sided")} if a else None)})

    label_lb, label_ub = gate.get("critical_recall_lower_bound_observed"), gate.get("false_alarm_upper_bound_observed")
    awo = gate.get("artwork_level_observed") or {}
    art_lb = awo.get("critical_recall_lower_bound", (art.get("critical_main") or {}).get("lower_95_one_sided"))
    art_ub = awo.get("false_alarm_upper_bound", acl.get("upper_95_one_sided"))

    def ok_lb(v):
        return None if v is None else v >= gate_recall

    def ok_ub(v):
        return None if v is None else v <= gate_fa

    ver = pr.get("verifier_sources_sha256") or {}
    active = pr.get("active_config") or {}
    summary_ts = pr.get("ts")
    runs = []
    for r in _jsonl(_eval_dir() / "runs.jsonl"):
        runs.append({"ts": r.get("ts"), "mode": r.get("mode"), "seed": r.get("seed"), "historical": bool(r.get("historical")),
                     "source": r.get("source"), "labels": r.get("labels"), "classes": r.get("classes"),
                     "per_class": r.get("per_class"), "critical": r.get("critical"), "holdout": r.get("holdout"),
                     "major": r.get("major"), "false_alarms": r.get("false_alarms"), "wall_s": r.get("wall_s"),
                     "verifier_sha256": r.get("verifier_sha256"), "seed_used_before": r.get("seed_used_before"),
                     "reported": r.get("seed") == pr.get("seed") and r.get("ts") == summary_ts})

    caveats = [{"id": i + 1, "title": _caveat_title(t, i), "text": t} for i, t in enumerate(ev.get("validity_caveats") or [])]

    return {
        "available": True,
        "title": ev.get("title"),
        "notice": C.SYNTHETIC_NOTICE,
        "run": {
            "mode": pr.get("mode"), "seed": pr.get("seed"), "seed_used_before": pr.get("seed_used_before"),
            "seeds_logged_before": pr.get("seeds_logged_before") or [], "ts": summary_ts,
            "per_class": per_class_n, "classes": len([1 for _ in ev.get("per_class") or []]) or None,
            "variants": pr.get("variants"), "clean_lots_per_variant": pr.get("clean_lots_per_variant"),
            "holdout_included": pr.get("holdout_included"),
            "labels": cases.get("total", run.get("labels")), "clean": cases.get("clean"), "defective": cases.get("defective"),
            "workers": run.get("workers"), "wall_s": run.get("wall_s"), "labels_per_s": run.get("labels_per_s"),
            "mean_compile_s": run.get("mean_compile_s_per_label_in_pool"), "mean_verify_s": run.get("mean_verify_s_per_label_in_pool"),
            "p95_verify_s": run.get("p95_verify_s"), "elapsed_s": ev.get("elapsed_s"),
            "definition_caught": pr.get("definition_caught"), "verifier_inputs": pr.get("verifier_inputs"),
            "verifier_sha256": ver.get("combined"), "verifier_files": ver.get("files") or {},
            "rule_packs": active.get("rule_packs") or {}, "symbol_pack": active.get("symbol_pack") or {},
            "label_version": active.get("label_version"), "machine": pr.get("machine") or {},
        },
        "gate": {
            "recall_target": gate_recall, "fa_target": gate_fa, "confidence": gate.get("confidence", 0.95),
            "scope": gate.get("scope"), "passed": bool(gate.get("passed")),
            "passed_label": bool(gate.get("passed_label_level", gate.get("passed"))),
            "passed_artwork": bool(gate.get("passed_artwork_level")),
            "label": {"recall_lb": label_lb, "fa_ub": label_ub, "recall_ok": ok_lb(label_lb), "fa_ok": ok_ub(label_ub)},
            "artwork": {"recall_lb": art_lb, "fa_ub": art_ub, "recall_ok": ok_lb(art_lb), "fa_ok": ok_ub(art_ub)},
            "min_n_zero_miss": gate.get("min_n_zero_miss_for_target", stats.min_n_zero_miss(gate_recall)),
            "min_clean_artworks": gate.get("min_clean_artworks_zero_fa_for_target", stats.min_n_zero_miss(1 - gate_fa)),
            "per_class_n": per_class_n,
            "per_class_lb_zero_miss": round(stats.cp_lower(per_class_n, per_class_n), 5),
        },
        "pooled": pooled,
        "clean": {"n": clean.get("n_clean"), "false_alarms": clean.get("false_alarms"), "rate": clean.get("rate"),
                  "ub": clean.get("upper_95_one_sided"), "warnings": clean.get("warnings"),
                  "artwork": ({"n": acl.get("n_artworks"), "lots_per_artwork": acl.get("lots_per_artwork"),
                               "false_alarms": acl.get("false_alarm_artworks"), "ub": acl.get("upper_95_one_sided")}
                              if acl else None),
                  "example": _example_file("CLEAN") is not None},
        "artwork_definition": art.get("definition"),
        "precision_label_level": ev.get("precision_label_level"),
        "classes": _class_rows(ev),
        "caveats": caveats,
        "qa": [q for q in (_qa_set("qa2", "QA set 2", ev.get("qa2_adversarial")),
                           _qa_set("qa1", "QA set 1", ev.get("qa_adversarial"))) if q],
        "throughput": _throughput(ev.get("throughput")),
        "runs": runs,
    }


def _eval_sig() -> str:
    d = _eval_dir()
    s, p = core.eval_paths()
    return "|".join(core.file_sig(x) for x in (s, p, d / "runs.jsonl", d / "examples"))


@router.get("/summary")
def summary() -> dict:
    """Everything the Validation page shows at first sight (cached until an evaluation file changes)."""
    return _summary(_eval_sig())


# ----------------------------------------------------------------------------- one class
@functools.lru_cache(maxsize=2)
def _case_index(sig: str) -> dict:  # noqa: ARG001
    d = _eval_dir()
    reports = {r.get("case_id"): r for r in _jsonl(d / "verifier_reports.jsonl")}
    by_class: dict[str, list[tuple[dict, dict]]] = {}
    for g in _jsonl(d / "ground_truth.jsonl"):
        cls = g.get("defect") or "CLEAN"
        by_class.setdefault(cls, []).append((g, reports.get(g.get("case_id"), {})))
    return by_class


def _class_detail(cls: str) -> dict:
    s = summary()
    if not s.get("available"):
        raise HTTPException(404, NO_EVAL)
    d = _eval_dir()
    idx = _case_index("|".join(core.file_sig(d / f) for f in ("ground_truth.jsonl", "verifier_reports.jsonl")))
    row = next((r for r in s["classes"] if r["id"] == cls), None)
    if row is None and cls != "CLEAN":
        raise HTTPException(404, f"unknown seeded-defect class {cls}")
    pairs = idx.get(cls, [])

    markets, packs, variants, verdicts, fired = Counter(), Counter(), set(), Counter(), Counter()
    expected_all: set[str] = set()
    risks = []
    for g, r in pairs:
        _, mk, pk = _variant_parts(str(g.get("variant_id", "")))
        markets[mk] += 1
        packs[pk] += 1
        variants.add(g.get("variant_id"))
        verdicts[r.get("verdict", "?")] += 1
        fired.update(r.get("failed") or [])
        expected_all.update(g.get("expected") or [])
        if r.get("risk") is not None:
            risks.append(r["risk"])

    ex_path = _example_file(cls)
    example = None
    if ex_path is not None:
        case_id = ex_path.stem.split("_")[1] if "_" in ex_path.stem else None
        g, r = next(((g, r) for g, r in pairs if g.get("case_id") == case_id), ({}, {}))
        expected = g.get("expected") or []
        failed = r.get("failed") or []
        msgs = r.get("messages") or {}
        example = {
            "case_id": case_id, "variant": g.get("variant_id"), "lot": g.get("lot"),
            # the proofs are at most ~1,200 px wide: served as they are (crisp on a 2x screen in a 640 px sheet)
            "url": core.file_url(ex_path), "full": core.file_url(ex_path),
            "mutation": g.get("mutation") or None, "verdict": r.get("verdict"), "risk": r.get("risk"),
            "expected": expected,
            "failed": [{"check": c, "message": msgs.get(c), "expected": c in expected} for c in failed],
            "matched": [c for c in failed if c in expected],
            "warned": r.get("warned") or [],
            "t_verify_s": r.get("t_verify"),
        }

    n = len(pairs)
    out: dict[str, Any] = {
        "id": cls,
        "row": row,
        "cases": n,
        "artworks": len(variants),
        "by_market": [{"key": k, "n": v} for k, v in sorted(markets.items(), key=lambda kv: ("US", "EU", "JP").index(kv[0]) if kv[0] in ("US", "EU", "JP") else 9)],
        "by_pack": [{"key": k, "n": v} for k, v in sorted(packs.items(), key=lambda kv: ("UNIT", "BOX", "SHIPPER").index(kv[0]) if kv[0] in ("UNIT", "BOX", "SHIPPER") else 9)],
        "verdicts": dict(verdicts),
        "mean_risk": round(sum(risks) / len(risks), 1) if risks else None,
        "checks_fired": [{"check": c, "n": k, "expected": c in expected_all} for c, k in fired.most_common(10)],
        "expected_checks": sorted(expected_all),
        "example": example,
        "per_class_lb_zero_miss": s["gate"]["per_class_lb_zero_miss"],
        "min_n_zero_miss": s["gate"]["min_n_zero_miss"],
    }
    if cls == "CLEAN":
        out["clean"] = s["clean"]
    return out


@router.get("/classes/{class_id}")
def class_detail(class_id: str) -> dict:
    """One seeded-defect class (D01 ... H02) or ``CLEAN``: example proof, mutation, checks, case spread."""
    return _class_detail(class_id.strip().upper())


# ----------------------------------------------------------------------------- showcase change timings
def _summary_language_runs(sc: dict, ts: dict, lang: list[dict]) -> dict | None:
    """The language-step timings of out/eval/summary.json, named by the provider its showcase runs recorded (a call
    whose output the rule checks rejected is recorded as "rules" with a fallback reason: the model was still called)."""
    if not lang:
        return None
    rows = [*(sc.get("regwatch") or []), sc.get("prompt_refused") or {}, sc.get("genai_phrase") or {}]
    provs = sorted({str(r.get("provider")) for r in rows
                    if isinstance(r, dict) and r.get("provider") and not r.get("fallback_reason")})
    prov = provs[0] if len(provs) == 1 else None
    return {"key": prov or "summary", "label": LANG_PROVIDER.get(prov or "", "language model"),
            "model": core.PROVIDER_LABELS.get("ollama", "").replace(" (local)", "") if prov == "ollama" else None,
            "measured_on": sc.get("measured_on"), "runs": ts.get("runs", 1), "source": "out/eval/summary.json",
            "steps": {x["key"]: {"median_s": x["median_s"], "min_s": x["min_s"], "max_s": x["max_s"], "calls": None}
                      for x in lang}}


def _gemini_language_runs() -> dict | None:
    """Gemini API timings of the language steps from the newest ``docs/evidence_*_gemini`` folder: every model call of
    the ``showcase --provider gemini`` runs (median and range over calls); the folder's README names the model."""
    for d in sorted((C.ROOT / "docs").glob("evidence_*_gemini"), reverse=True):
        rows = [r for r in _jsonl(d / "showcase_runs_gemini.jsonl") if r.get("provider") == "gemini"]
        if not rows:
            continue
        steps = {}
        for key, _label, _what in LANG_STEPS:
            vals = [float(v) for r in rows for v in (r.get(key) or []) if isinstance(v, (int, float))]
            if vals:
                steps[key] = {"median_s": round(statistics.median(vals), 3), "min_s": min(vals), "max_s": max(vals),
                              "calls": len(vals)}
        if not steps:
            continue
        readme = d / "README.md"
        m = re.search(r"answered by `([^`]+)`", readme.read_text(encoding="utf-8")) if readme.exists() else None
        return {"key": "gemini", "label": LANG_PROVIDER["gemini"], "model": llm.gemini_display_name(m.group(1)) if m else None,
                "measured_on": max(str(r.get("measured_on") or "") for r in rows) or None, "runs": len(rows),
                "source": f"docs/{d.name}", "steps": steps}
    return None


@functools.lru_cache(maxsize=4)
def _showcase(eval_sig: str, sig: str) -> dict:  # noqa: ARG001
    ev = core.eval_summary()
    sc = (ev or {}).get("showcase_changes")
    if not sc:
        return {"available": False, "message": "No showcase timings in out/eval/summary.json - run "
                                                "`python -m labeltwin showcase --approve`."}
    ts = sc.get("timing_stats") or {}
    live = state.changes()
    changes = []
    for cid in ("C1", "C2", "C3"):
        c = sc.get(cid)
        if not c:
            continue
        mt = c.get("machine_time_s") or {}
        st_ = ts.get(cid) or {"median": mt.get("total"), "min": mt.get("total"), "max": mt.get("total"),
                              "values": [mt.get("total")]}
        steps = [{"key": k, "label": STEP_LABELS.get(k, k.replace("_", " ")), "s": v}
                 for k, v in mt.items() if k != "total" and isinstance(v, (int, float))]
        lv = live.get(cid)
        lt = (lv or {}).get("timing_s") or {}
        aff = c.get("affected_variants") or 0
        changes.append({
            "id": cid, "change_order": c.get("change_order"), "type": c.get("type"),
            "type_label": TYPE_LABELS.get(c.get("type"), str(c.get("type", "")).replace("_", " ").capitalize()),
            "affected": aff, "by_market": c.get("by_market") or {}, "by_pack": c.get("by_pack_level") or {},
            "languages": c.get("languages") or [],
            "outcome": c.get("new_versions_verdicts") or c.get("verdicts_after") or {},
            "median_s": st_.get("median"), "min_s": st_.get("min"), "max_s": st_.get("max"), "values": st_.get("values") or [],
            "per_variant_s": round(st_["median"] / aff, 2) if aff and st_.get("median") is not None else None,
            "steps": steps, "steps_total_s": mt.get("total"),
            "this_session": ({"total_s": lt.get("total"), "status": lv.get("status"),
                              "steps": [{"key": k, "label": STEP_LABELS.get(k, k), "s": v} for k, v in lt.items()
                                        if k != "total" and isinstance(v, (int, float))]} if lv and lt else None),
        })

    def stat(key, label, what):
        v = ts.get(key)
        if not isinstance(v, dict) or v.get("median") is None:
            return None
        return {"key": key, "label": label, "what": what, "median_s": v.get("median"), "min_s": v.get("min"),
                "max_s": v.get("max")}

    lang = [x for x in (stat(k, label, what) for k, label, what in LANG_STEPS) if x]
    models = [m for m in (_gemini_language_runs(), _summary_language_runs(sc, ts, lang)) if m]
    return {"available": True, "measured_on": sc.get("measured_on"), "runs": ts.get("runs", 1),
            "fingerprint": ts.get("fingerprint"), "command": "python -m labeltwin showcase --approve",
            "changes": changes, "language_steps": lang, "language_models": models,
            "demo_reset": stat("demo_reset_s", "Demo reset", "45 baseline labels, graph and ledger"),
            "story_total": stat("total_wall_s", "Whole showcase story", "every step of the demo, end to end"),
            "variance_note": "Machine time varies by up to +/- 40 % between runs on this laptop (CPU load, OneDrive, "
                             "Ollama in memory): quote the median with its range."}


@router.get("/showcase")
def showcase() -> dict:
    """Measured machine time of the showcase changes C1-C3 and this demo session's own timings."""
    return _showcase(_eval_sig(), core.state_sig())
