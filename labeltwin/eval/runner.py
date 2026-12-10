"""Evaluation runner: seeded defects x several ERP lots per variant -> blind verification -> scoring.

Each worker process compiles a LabelSpec for (variant, lot), lets the SEEDER mutate it (defective
cases only), renders PDF + PNG, and hands ONLY the artifact bytes plus the print job ticket
(variant, lot) to ``verify.verify_bytes``. Ground truth and verifier outputs are written to
separate files; :mod:`.scorer` is the only reader of the ground truth. Throughput is measured with
one worker and with a warm pool of N workers, and projected to large portfolios.

Protocol: development runs (``--dev``, different seed, small, hold-out classes excluded) were used
to debug the main classes; the final run uses a seed that no logged run has used before, full volume
and includes the two hold-out classes; the sha256 of the verifier sources is recorded so the frozen
verifier is known. EVERY run (development or final) is appended to ``out/eval/runs.jsonl`` (mode, seed,
verifier hash, headline numbers) - an append-only log that ``demo-reset`` never touches - and to the
audit ledger as an ``evaluation`` event. ``examples/`` is cleared at the start of each run.
Throughput is measured ``reps`` times; the summary reports the median and the range.
"""
from __future__ import annotations

import csv
import json
import os
import platform
import shutil
import statistics
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .. import config as C
from .. import ledger, masterdata, rules, verify
from ..compiler import build_spec, render_spec
from ..layout import LayoutError
from . import adversarial, charts, scorer, seeder

OUT = C.OUT / "eval"
VALIDITY_CAVEATS = [
    "In-distribution test: clean and defective labels are rendered by LabelTwin's own compiler (vector PDF with a "
    "real text layer + pixel-exact 300 dpi PNG). Third-party artwork, scans, photos and printed labels were not "
    "evaluated; expect lower recall and more false alarms there.",
    "Symbol recognition compares against templates from the same symbol library that drew the labels.",
    "Defects are injected into the LabelSpec before rendering (simulated artwork errors), one defect per label. "
    "Combined defects, subtle typography/colour errors and print-quality grades (ISO/IEC 15415/15416) are outside "
    "the evaluated set.",
    "The verifier receives the print job ticket (variant + ERP lot), as a print-inspection station would from the "
    "work order; it never sees the LabelSpec, Label-BOM or ground truth.",
    "Pooled critical recall depends on the seeded class mix (18 classes x 90); each class alone (n = 90, 0 misses) "
    "only supports a 96.7% lower bound. A real defect mix differs.",
    "Labels are clustered, not independent trials: the clean set is 45 artworks x 6 lots that differ only in lot, "
    "dates and UDI, and the 45 artworks come from 9 templates (3 markets x 3 pack levels). The label-level bounds "
    "assume independence; the artwork-level (cluster) bounds count one trial per artwork / per (class, variant) "
    "and are reported next to them. The go-live gate is met at label level only.",
    "Hold-out classes H01/H02 were excluded from development runs, but they were also seeded in earlier final-mode "
    "runs and use the same check families as D02 (GS1 HRI) and D05 (symbol presence): they show that those generic "
    "checks generalise to a new mutation, not independent adversarial testing.",
    "Protocol: every run is logged in out/eval/runs.jsonl (mode, seed, verifier sha256, headline numbers). The final "
    "run uses a seed no logged run used before. The previous final seed (20261201) had been run once before the last "
    "verifier edits of the first QA stage; QA's re-run on a fresh seed (4242) with that frozen verifier gave the same "
    "results.",
    "Two independent QA passes seeded defect types the generator did not produce: QA1 15 types (9/15 blocked before "
    "its fixes) and QA2 9 types (3/9 blocked before its fixes: wrong NP / guidewire / usable length, shipper "
    "breakdown, a second conflicting use-by date and covered 'Rx only' passed). The verifier was changed against "
    "exactly those findings and D20-D23 were added from them, so both sets are regression sets now - the QA2 "
    "before-fix result (3/9) is the honest generalisation evidence.",
]
VERIFIER_SOURCES = ["verify.py", "checks.py", "evidence.py", "vision.py", "artifact.py", "rules.py", "udi.py",
                    "symbols.py", "masterdata.py", "copydeck.py", "badges.py", "textfmt.py", "dates.py", "specvalues.py"]
RUNS_LOG = OUT / "runs.jsonl"
_G: dict = {}


def eval_active() -> dict:
    """Frozen evaluation configuration: released rule packs + the adopted EU symbol pack (Amd 1:2025)."""
    act = rules.load_active(state_dir=Path("__no_state__"))
    act = json.loads(json.dumps(act))
    act["symbol_pack"]["EU"] = "ISO15223-1:2021+A1:2025"
    return act


def _init():
    md = masterdata.load({})
    _G.update(md=md, active=eval_active())
    _G["engine"] = rules.RuleEngine(md, _G["active"])


def _work(case: dict) -> tuple[dict, dict]:
    """(ground-truth row, verifier row) for one case. Runs in a worker process."""
    if not _G:
        _init()
    md, eng, act = _G["md"], _G["engine"], _G["active"]
    t0 = time.perf_counter()
    gt = {**case, "seed_ok": True, "mutation": None}
    if case["defect"]:
        d = seeder.CLASSES[case["defect"]]
        gt.update(severity=d.severity, group=d.group, expected=sorted(d.expected), title=d.title)
    try:
        spec = build_spec(case["variant_id"], "v1", md=md, engine=eng, lot=case["lot"])
        if case["defect"]:
            gt["mutation"] = seeder.apply(case, spec, md)
        pdf, png, _ = render_spec(spec)
    except (seeder.SeedError, LayoutError) as exc:
        gt.update(seed_ok=False, seed_error=f"{type(exc).__name__}: {exc}")
        return gt, {"case_id": case["case_id"], "error": "not seeded"}
    t1 = time.perf_counter()
    ann = None
    if case.get("example"):
        ann = Path(case["example"]) / f"{case['defect'] or 'CLEAN'}_{case['case_id']}_{case['variant_id']}.png"
        ann.parent.mkdir(parents=True, exist_ok=True)
    rep = verify.verify_bytes(pdf, png, variant_hint=case["variant_id"], batch_hint=case["lot"], active=act, md=md,
                              annotate_to=ann)
    t2 = time.perf_counter()
    vr = {"case_id": case["case_id"], "verdict": rep["verdict"], "risk": rep["risk_score"],
          "failed": [r["id"] for r in rep["checks"] if r["status"] == "fail"],
          "warned": [r["id"] for r in rep["checks"] if r["status"] == "warn"],
          "messages": {r["id"]: r["message"][:220] for r in rep["checks"] if r["status"] in ("fail", "warn")},
          "t_compile": round(t1 - t0, 4), "t_verify": round(t2 - t1, 4)}
    return gt, vr


def _verifier_hash() -> dict:
    files = {f: C.sha256_file(C.ROOT / "labeltwin" / f) for f in VERIFIER_SOURCES}
    files["rules/*.yaml"] = C.sha256_obj({p.name: C.sha256_file(p) for p in sorted((C.ROOT / "rules").glob("*.yaml"))})
    return {"files": files, "combined": C.sha256_obj(files)}


def logged_runs() -> list[dict]:
    if not RUNS_LOG.exists():
        return []
    return [json.loads(ln) for ln in RUNS_LOG.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _log_run(summary: dict) -> dict:
    """Append the run to out/eval/runs.jsonl (never wiped) and to the audit ledger."""
    pr = summary["protocol"]
    row = {"ts": pr["ts"], "mode": pr["mode"], "seed": pr["seed"], "per_class": pr["per_class"],
           "classes": len(summary["per_class"]), "holdout_included": pr["holdout_included"],
           "verifier_sha256": pr["verifier_sources_sha256"]["combined"], "labels": summary["cases"]["total"],
           "critical": [summary["critical_main"]["caught"], summary["critical_main"]["n"]],
           "holdout": [summary["holdout"]["caught"], summary["holdout"]["n"]],
           "major": [summary["major"]["caught"], summary["major"]["n"]],
           "false_alarms": [summary["clean"]["false_alarms"], summary["clean"]["n_clean"]],
           "seed_used_before": pr.get("seed_used_before"), "wall_s": summary["run"]["wall_s"]}
    RUNS_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(RUNS_LOG, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    try:
        ledger.append("evaluation", row, actor={"type": "agent", "id": "Evaluation harness"})
    except ledger.LedgerError:
        pass
    return row


def run(seed: int = 20261130, per_class: int = 90, clean_lots: int = 6, include_holdout: bool = True,
        workers: int | None = None, dev: bool = False, bench: bool = True, reps: int = 3) -> dict:
    t0 = time.perf_counter()
    md = masterdata.load({})
    used = sorted({r["seed"] for r in logged_runs()})
    cases = seeder.plan(md, seed, per_class, clean_lots, include_holdout)
    out = OUT / ("dev" if dev else "")
    out.mkdir(parents=True, exist_ok=True)
    for sub in ("examples",) + (() if dev else ("qa_adversarial", "qa2_adversarial")):
        if (out / sub).exists():                      # never mix outputs of different runs
            shutil.rmtree(out / sub)
    seen = set()
    for c in cases:                                   # one annotated example per class
        key = c["defect"] or "CLEAN"
        if key not in seen:
            c["example"] = str(out / "examples")
            seen.add(key)
    workers = workers or min(16, max(1, (os.cpu_count() or 2) - 2))
    t1 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers, initializer=_init) as ex:
        results = list(ex.map(_work, cases, chunksize=4))
    wall = time.perf_counter() - t1
    gt_path, rep_path = out / "ground_truth.jsonl", out / "verifier_reports.jsonl"
    with open(gt_path, "w", encoding="utf-8", newline="\n") as g, open(rep_path, "w", encoding="utf-8", newline="\n") as r:
        for gt, vr in results:
            g.write(json.dumps(gt, ensure_ascii=False, sort_keys=True) + "\n")
            r.write(json.dumps(vr, ensure_ascii=False, sort_keys=True) + "\n")
    sc = scorer.score(gt_path, rep_path)
    ok = [vr for _, vr in results if "verdict" in vr]
    tc = sorted(v["t_compile"] for v in ok)
    tv = sorted(v["t_verify"] for v in ok)
    run_stats = {"labels": len(ok), "workers": workers, "wall_s": round(wall, 1),
                 "labels_per_s": round(len(ok) / wall, 2),
                 "mean_compile_s_per_label_in_pool": round(sum(tc) / len(tc), 3),
                 "mean_verify_s_per_label_in_pool": round(sum(tv) / len(tv), 3),
                 "p95_verify_s": round(tv[int(0.95 * (len(tv) - 1))], 3)}
    summary = {
        "title": "LabelTwin seeded-defect evaluation of the blind Verify agent (synthetic demo data)",
        "protocol": {"mode": "development" if dev else "final", "seed": seed, "per_class": per_class,
                     "seed_used_before": seed in used, "seeds_logged_before": used,
                     "clean_lots_per_variant": clean_lots, "holdout_included": include_holdout,
                     "variants": len(md.variants()), "lots_per_sku_available": len(md.lots(next(iter(md.skus)), "RELEASED")),
                     "active_config": eval_active(),
                     "definition_caught": "verdict FAIL and at least one failing check is an expected check of the class",
                     "verifier_inputs": "artifact bytes (PDF text layer + 300 dpi PNG) + job ticket (variant, lot) + "
                                        "master data + active rule packs; never the spec, BOM or ground truth",
                     "verifier_sources_sha256": _verifier_hash(), "ts": C.utc_now(),
                     "machine": {"cpu_threads": os.cpu_count(), "python": platform.python_version(),
                                 "platform": platform.platform()}},
        "cases": {"total": len(cases), "clean": sum(1 for c in cases if not c["defect"]),
                  "defective": sum(1 for c in cases if c["defect"]),
                  "not_seeded": sum(1 for g, _ in results if not g["seed_ok"])},
        **sc, "run": run_stats, "validity_caveats": VALIDITY_CAVEATS}
    if bench and not dev:
        summary["throughput"] = benchmark_repeated(workers, reps)
    if not dev:
        t = time.perf_counter()
        summary["qa_adversarial"] = adversarial.run(out / "qa_adversarial")
        summary["qa_adversarial"]["wall_s"] = round(time.perf_counter() - t, 1)
        t = time.perf_counter()
        summary["qa2_adversarial"] = adversarial.run_qa2(out / "qa2_adversarial")
        summary["qa2_adversarial"]["wall_s"] = round(time.perf_counter() - t, 1)
    summary["elapsed_s"] = round(time.perf_counter() - t0, 1)
    summary["run_log"] = _log_run(summary)
    C.write_json(out / "summary.json", summary)
    _per_class_csv(summary, out / "per_class.csv")
    if not dev:
        summary["charts"] = charts.make_all(summary)
        C.write_json(out / "summary.json", summary)
        from ..showcase import merge_into_eval_summary     # keep the measured C1-C3 times in the summary
        merge_into_eval_summary()
    return summary


def _per_class_csv(summary: dict, path: Path) -> None:
    cols = ["class", "title", "group", "severity", "markets", "n", "caught", "blocked", "recall",
            "lower_95_one_sided", "n_misses", "seed_failed", "extra_failing_checks_per_caught"]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in summary["per_class"]:
            w.writerow(r)
        cl = summary["clean"]
        w.writerow({"class": "CLEAN", "title": "Clean labels (false alarms)", "group": "clean", "n": cl["n_clean"],
                    "blocked": cl["false_alarms"], "recall": "", "lower_95_one_sided": ""})


# ----------------------------------------------------------------------------- throughput
def _compile_job(args):
    if not _G:
        _init()
    vid, lot = args
    t0 = time.perf_counter()
    pdf, png, _ = render_spec(build_spec(vid, "v1", md=_G["md"], engine=_G["engine"], lot=lot))
    return vid, lot, pdf, png, time.perf_counter() - t0


def _verify_job(args):
    if not _G:
        _init()
    vid, lot, pdf, png = args
    t0 = time.perf_counter()
    rep = verify.verify_bytes(pdf, png, variant_hint=vid, batch_hint=lot, active=_G["active"], md=_G["md"])
    return rep["verdict"], time.perf_counter() - t0


def benchmark_repeated(workers: int, reps: int = 3) -> dict:
    """:func:`benchmark` ``reps`` times: the median of each figure is reported, with min-max and every run."""
    runs = [benchmark(workers) for _ in range(max(1, reps))]
    keys = ("compile_s_per_label_1_worker", "verify_s_per_label_1_worker", "compile_wall_s_per_label_pool",
            "verify_wall_s_per_label_pool", "speedup_verify", "speedup_compile")
    med = {k: round(statistics.median(r[k] for r in runs), 4) for k in keys}
    rng = {k: [min(r[k] for r in runs), max(r[k] for r in runs)] for k in keys}
    pj = {k: [r["projection"][k] for r in runs] for k in ("reverify_minutes", "recompile_and_reverify_minutes")}
    out = {**runs[0], **med, "repetitions": len(runs), "range": rng,
           "compile_s_per_label_1_worker_by_market": {m: round(statistics.median(r["compile_s_per_label_1_worker_by_market"][m]
                                                                               for r in runs), 3)
                                                      for m in runs[0]["compile_s_per_label_1_worker_by_market"]},
           "runs": [{k: r[k] for k in keys} | {"projection": r["projection"]} for r in runs]}
    out["projection"] = {**runs[0]["projection"], **{k: round(statistics.median(v), 1) for k, v in pj.items()},
                         "range": {k: [min(v), max(v)] for k, v in pj.items()},
                         "basis": runs[0]["projection"]["basis"] + f"; median of {len(runs)} repetitions"}
    return out


def benchmark(workers: int, reps: int = 4) -> dict:
    """Compile and verify seconds per label: 1 worker (sequential) vs a warm pool of ``workers``."""
    _init()
    md = _G["md"]
    jobs = [(v, md.skus[C.split_variant(v)[0]].lot) for v in md.variants()]
    _compile_job(jobs[0])                                       # warm-up (fonts, templates)
    t = time.perf_counter()
    built = [_compile_job(j) for j in jobs]
    c1 = (time.perf_counter() - t) / len(jobs)
    _verify_job(built[0][:4])
    t = time.perf_counter()
    for b in built:
        _verify_job(b[:4])
    v1 = (time.perf_counter() - t) / len(built)
    many = jobs * reps
    with ProcessPoolExecutor(max_workers=workers, initializer=_init) as ex:
        list(ex.map(_compile_job, jobs[:workers]))              # warm the pool
        t = time.perf_counter()
        comp = list(ex.map(_compile_job, many, chunksize=2))
        cw = time.perf_counter() - t
        t = time.perf_counter()
        ver = list(ex.map(_verify_job, [c[:4] for c in comp], chunksize=2))
        vw = time.perf_counter() - t
    by_market = {m: round(sum(b[4] for b in built if C.split_variant(b[0])[1] == m) / 15, 3) for m in C.MARKETS}
    return {"labels_1_worker": len(jobs), "labels_pool": len(many), "pool_workers": workers,
            "compile_s_per_label_1_worker": round(c1, 3), "verify_s_per_label_1_worker": round(v1, 3),
            "compile_s_per_label_1_worker_by_market": by_market,
            "compile_wall_s_per_label_pool": round(cw / len(many), 4),
            "verify_wall_s_per_label_pool": round(vw / len(many), 4),
            "verify_verdicts_pool": {k: sum(1 for v in ver if v[0] == k) for k in ("PASS", "PASS WITH WARNINGS", "FAIL")},
            "speedup_verify": round(v1 / (vw / len(many)), 1), "speedup_compile": round(c1 / (cw / len(many)), 1),
            "projection": {
                "variants": 50000, "workers": workers,
                "reverify_minutes": round(50000 * vw / len(many) / 60, 1),
                "recompile_and_reverify_minutes": round(50000 * (cw + vw) / len(many) / 60, 1),
                "basis": f"measured warm-pool wall time per label on this laptop ({os.cpu_count()} threads), "
                         "linear extrapolation; excludes I/O to a PLM/DAM system"}}
