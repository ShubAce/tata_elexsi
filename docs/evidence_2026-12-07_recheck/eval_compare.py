"""Compare every verdict-level number of a fresh eval run with the frozen jury evidence (read-only).

usage: python eval_compare.py FROZEN_summary.json NEW_summary.json
Exit 0 = identical verdicts and counts; 1 = differences (listed).
"""
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")
frozen = json.load(open(sys.argv[1], encoding="utf-8"))
new = json.load(open(sys.argv[2], encoding="utf-8"))
diffs, same = [], 0


def cmp(path, a, b):
    global same
    if a != b:
        diffs.append(f"{path}: frozen={a!r} new={b!r}")
    else:
        same += 1


def get(d, path):
    for k in path.split("."):
        if not isinstance(d, dict) or k not in d:
            return "<missing>"
        d = d[k]
    return d


SCALARS = [
    "protocol.mode", "protocol.seed", "protocol.per_class", "protocol.clean_lots_per_variant",
    "protocol.holdout_included", "protocol.variants", "protocol.definition_caught",
    "cases.total", "cases.clean", "cases.defective", "cases.not_seeded",
    "precision_label_level",
]
for grp in ("critical_main", "holdout", "major", "all_defects"):
    for k in ("n", "caught", "blocked", "recall", "lower_95_one_sided", "ci95_two_sided", "classes"):
        SCALARS.append(f"{grp}.{k}")
for k in ("n_clean", "false_alarms", "rate", "upper_95_one_sided", "warnings", "details"):
    SCALARS.append(f"clean.{k}")
for grp in ("critical_main", "holdout", "major"):
    for k in ("n_units", "caught_units", "cases", "lower_95_one_sided"):
        SCALARS.append(f"artwork_level.{grp}.{k}")
for k in ("n_artworks", "lots_per_artwork", "false_alarm_artworks", "upper_95_one_sided"):
    SCALARS.append(f"artwork_level.clean.{k}")
for k in ("critical_recall_lower_bound_observed", "false_alarm_upper_bound_observed", "passed", "passed_label_level",
          "passed_artwork_level", "artwork_level_observed", "scope", "min_n_zero_miss_for_target",
          "min_clean_artworks_zero_fa_for_target"):
    SCALARS.append(f"gate.{k}")
for k in ("labels",):
    SCALARS.append(f"run.{k}")
for qa in ("qa_adversarial", "qa2_adversarial"):
    for k in ("n", "n_new_types", "blocked", "localised", "task_examples_blocked", "control_pass"):
        if get(frozen, f"{qa}.{k}") != "<missing>":
            SCALARS.append(f"{qa}.{k}")

for p in SCALARS:
    cmp(p, get(frozen, p), get(new, p))

# per class: every field except timings
fc = {r["class"]: r for r in frozen.get("per_class", [])}
nc = {r["class"]: r for r in new.get("per_class", [])}
cmp("per_class.classes", sorted(fc), sorted(nc))
for c in sorted(fc):
    a, b = fc[c], nc.get(c, {})
    for k in sorted(set(a) | set(b)):
        if "_s" in k or k.endswith("time") or k.startswith("wall"):
            continue
        cmp(f"per_class.{c}.{k}", a.get(k), b.get(k))

# QA regression sets: per case verdict, failed checks, blocked/localised
for qa in ("qa_adversarial", "qa2_adversarial"):
    fa = {r["case"]: r for r in get(frozen, f"{qa}.cases") or []}
    na = {r["case"]: r for r in (get(new, f"{qa}.cases") if isinstance(get(new, f"{qa}.cases"), list) else [])}
    cmp(f"{qa}.case_ids", sorted(fa), sorted(na))
    for c in sorted(fa):
        for k in ("verdict", "failed", "blocked", "localised", "new_type"):
            if k in fa[c] or k in na.get(c, {}):
                cmp(f"{qa}.{c}.{k}", fa[c].get(k), na.get(c, {}).get(k))

# verifier fingerprint: expected to differ only where finding TEXT changed; list per file
ff = get(frozen, "protocol.verifier_sources_sha256.files") or {}
nf = get(new, "protocol.verifier_sources_sha256.files") or {}
changed = sorted(k for k in set(ff) | set(nf) if ff.get(k) != nf.get(k))

print(f"compared {same + len(diffs)} values: {same} identical, {len(diffs)} different")
for d in diffs:
    print("  DIFF", d)
print("verifier source files changed since the frozen run (text-only edits expected):", changed or "none")
print("frozen fingerprint", get(frozen, "protocol.verifier_sources_sha256.combined"))
print("new fingerprint   ", get(new, "protocol.verifier_sources_sha256.combined"))
print("headline new:", {k: get(new, k) for k in ("critical_main.caught", "critical_main.lower_95_one_sided",
                                                  "holdout.caught", "major.caught", "clean.false_alarms",
                                                  "clean.upper_95_one_sided", "cases.total")})
sys.exit(1 if diffs else 0)
