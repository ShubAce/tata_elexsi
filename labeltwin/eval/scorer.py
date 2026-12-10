"""Scorer - the ONLY component that reads the ground truth.

Joins ``ground_truth.jsonl`` (written by the runner from the seeder) with ``verifier_reports.jsonl``
(verifier outputs per case) and computes:

* per defect class: n seeded, n caught, recall, exact one-sided 95 % Clopper-Pearson lower bound.
  *Caught* = verdict FAIL (release blocked) AND at least one failing check is one of the class's
  expected checks (correct localisation). *Blocked* (any reason) is reported alongside.
* pooled recall for the main critical classes, the hold-out classes and the major classes;
* false alarms on clean labels (verdict FAIL) with the one-sided 95 % upper bound, warnings rate;
* label-level precision, attribution noise (extra failing checks per caught defect);
* every miss with the verifier's own messages (root-cause material);
* ARTWORK-LEVEL (cluster) results next to the label-level ones: the labels are not independent trials -
  the clean set is 45 artworks x several lots that differ only in lot, dates and UDI, and the seeded set
  repeats each (class, variant) a few times. A defect unit (class, variant) counts as caught only if
  every one of its cases was caught; a clean artwork counts as a false alarm if any of its lots failed.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from .seeder import CLASSES
from .stats import cp_lower, cp_two_sided, cp_upper, min_n_zero_miss

GATE = {"critical_recall_lower_bound": 0.995, "false_alarm_upper_bound": 0.05, "confidence": 0.95}


def _jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return [json.loads(ln) for ln in fh if ln.strip()]


def _pool(rows: list[dict]) -> dict:
    n = sum(r["n"] for r in rows)
    x = sum(r["caught"] for r in rows)
    b = sum(r["blocked"] for r in rows)
    lo2, hi2 = cp_two_sided(x, n)
    return {"n": n, "caught": x, "blocked": b, "recall": round(x / n, 5) if n else None,
            "lower_95_one_sided": round(cp_lower(x, n), 5), "ci95_two_sided": [round(lo2, 5), round(hi2, 5)]}


def score(gt_path: Path, rep_path: Path) -> dict:
    gt = {r["case_id"]: r for r in _jsonl(gt_path)}
    rep = {r["case_id"]: r for r in _jsonl(rep_path)}
    per = defaultdict(lambda: {"n": 0, "caught": 0, "blocked": 0, "extra_checks": 0, "misses": [], "seed_failed": 0})
    clean = {"n": 0, "fail": 0, "warn": 0, "false_alarms": []}
    units: dict[tuple, list[bool]] = defaultdict(list)          # (class, variant) -> caught per case
    clean_units: dict[str, list[bool]] = defaultdict(list)      # variant -> failed per clean lot
    for cid, g in gt.items():
        r = rep.get(cid)
        if g["defect"] is None:
            if r is None or r.get("error"):
                continue
            clean["n"] += 1
            clean_units[g["variant_id"]].append(r["verdict"] == "FAIL")
            if r["verdict"] == "FAIL":
                clean["fail"] += 1
                clean["false_alarms"].append({"case_id": cid, "variant_id": g["variant_id"], "lot": g["lot"],
                                              "failed": r["failed"], "messages": r["messages"]})
            elif r["verdict"] != "PASS":
                clean["warn"] += 1
            continue
        p = per[g["defect"]]
        if not g.get("seed_ok", True) or r is None or r.get("error"):
            p["seed_failed"] += 1
            continue
        p["n"] += 1
        exp = set(g["expected"])
        failed = set(r["failed"])
        blocked = r["verdict"] == "FAIL"
        hit = blocked and bool(failed & exp)
        p["blocked"] += blocked
        p["caught"] += hit
        units[(g["defect"], g["variant_id"])].append(hit)
        if hit:
            p["extra_checks"] += len(failed - exp)
        else:
            p["misses"].append({"case_id": cid, "variant_id": g["variant_id"], "lot": g["lot"], "mutation": g["mutation"],
                                "verdict": r["verdict"], "failed": sorted(failed), "messages": r["messages"]})
    rows = []
    for cid, d in CLASSES.items():
        if cid not in per:
            continue
        p = per[cid]
        rows.append({"class": cid, "title": d.title, "severity": d.severity, "group": d.group,
                     "markets": "+".join(d.markets), "n": p["n"], "caught": p["caught"], "blocked": p["blocked"],
                     "recall": round(p["caught"] / p["n"], 5) if p["n"] else None,
                     "lower_95_one_sided": round(cp_lower(p["caught"], p["n"]), 5),
                     "extra_failing_checks_per_caught": round(p["extra_checks"] / max(p["caught"], 1), 2),
                     "seed_failed": p["seed_failed"], "misses": p["misses"][:20], "n_misses": len(p["misses"])})
    main_crit = [r for r in rows if r["group"] == "main" and r["severity"] == "critical"]
    holdout = [r for r in rows if r["group"] == "holdout"]
    major = [r for r in rows if r["severity"] == "major"]
    defective_blocked = sum(r["blocked"] for r in rows)
    fa_n, fa_x = clean["n"], clean["fail"]
    pooled = _pool(main_crit)
    fa = {"n_clean": fa_n, "false_alarms": fa_x, "rate": round(fa_x / fa_n, 5) if fa_n else None,
          "upper_95_one_sided": round(cp_upper(fa_x, fa_n), 5), "warnings": clean["warn"],
          "details": clean["false_alarms"][:20]}
    gate_ok = (pooled["lower_95_one_sided"] >= GATE["critical_recall_lower_bound"]
               and fa["upper_95_one_sided"] <= GATE["false_alarm_upper_bound"])
    art = artwork_level(units, clean_units)
    art_ok = (art["critical_main"]["lower_95_one_sided"] >= GATE["critical_recall_lower_bound"]
              and art["clean"]["upper_95_one_sided"] <= GATE["false_alarm_upper_bound"])
    return {
        "per_class": rows,
        "critical_main": {**pooled, "classes": len(main_crit)},
        "holdout": _pool(holdout) | {"classes": len(holdout)},
        "major": _pool(major) | {"classes": len(major)},
        "all_defects": _pool(rows),
        "clean": fa,
        "precision_label_level": round(defective_blocked / (defective_blocked + fa_x), 5)
        if defective_blocked + fa_x else None,
        "artwork_level": art,
        "gate": {**GATE, "critical_recall_lower_bound_observed": pooled["lower_95_one_sided"],
                 "false_alarm_upper_bound_observed": fa["upper_95_one_sided"], "passed": gate_ok,
                 "passed_label_level": gate_ok, "passed_artwork_level": art_ok,
                 "artwork_level_observed": {"critical_recall_lower_bound": art["critical_main"]["lower_95_one_sided"],
                                            "false_alarm_upper_bound": art["clean"]["upper_95_one_sided"]},
                 "scope": "label level, in-distribution synthetic labels",
                 "min_n_zero_miss_for_target": min_n_zero_miss(GATE["critical_recall_lower_bound"]),
                 "min_clean_artworks_zero_fa_for_target": min_n_zero_miss(1 - GATE["false_alarm_upper_bound"])},
    }


def artwork_level(units: dict, clean_units: dict) -> dict:
    """Cluster-level (artwork-level) counts and exact bounds: one trial per (class, variant) / per clean artwork."""
    def pool(pred) -> dict:
        us = [v for (cid, _vid), v in units.items() if pred(CLASSES[cid])]
        n, x = len(us), sum(all(v) for v in us)
        return {"n_units": n, "caught_units": x, "cases": sum(len(v) for v in us),
                "lower_95_one_sided": round(cp_lower(x, n), 5)}
    n_art = len(clean_units)
    fa_art = sum(any(v) for v in clean_units.values())
    return {"definition": "unit = (defect class, label variant) for seeded defects, caught only if all its cases "
                          "were caught; clean unit = one artwork (variant), a false alarm if any of its lots failed",
            "critical_main": pool(lambda d: d.group == "main" and d.severity == "critical"),
            "holdout": pool(lambda d: d.group == "holdout"),
            "major": pool(lambda d: d.severity == "major"),
            "clean": {"n_artworks": n_art, "lots_per_artwork": round(sum(len(v) for v in clean_units.values())
                                                                     / max(n_art, 1), 1),
                      "false_alarm_artworks": fa_art, "upper_95_one_sided": round(cp_upper(fa_art, n_art), 5)}}
