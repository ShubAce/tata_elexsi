"""Stage-2 CLI commands (registered into ``python -m labeltwin``).

  llm-probe       probe local Ollama (5 s), start it if needed (<= 60 s), one JSON prompt (<= 240 s)
  impact          impact of change C1 / C2 / C3 (graph traversal, actions, ERP stock)
  change          implement an approved change C1 / C2 / C3 (recompile, verify, redline, ledger)
  approve-change  RA + QA e-signatures and release of an implemented change (e.g. C2 after `prompt --apply`)
  redline         redline two versions of one variant
  translate-qa    Translation QA of a translation-job file
  prompt          natural-language change request -> decision (-> implementation with --apply)
  regwatch        regulatory notices -> validated deltas (-> RA approval -> C1)
  author          GenAI drafting of a new warning phrase (PENDING until approved)
  approve-phrase  simulated RA (en) / linguist (other languages) approval of a drafted phrase
  preview-phrase  compile a box label with a drafted phrase (refused unless approved)
  eval            seeded-defect evaluation of the blind verifier (+ throughput, charts)
  demo-assets     write the deliberately defective EU label for the upload demo
  showcase        reset + Reg-Watch -> C1, prompt -> C2, C3, GenAI phrase flow, Translation QA
"""
from __future__ import annotations

import json
import time

from . import config as C
from . import ledger


def _p(obj) -> None:
    print(json.dumps(obj, indent=1, ensure_ascii=False, default=str))


def cmd_llm_probe(args) -> int:
    from . import llm
    r = llm.probe(model=args.model)
    ledger.append("llm_probe", {k: r.get(k) for k in ("model", "server_up", "model_present", "latency_s", "json_valid",
                                                      "answer_correct", "recommended_default", "decision")})
    _p(r)
    return 0


def cmd_impact(args) -> int:
    from . import changes, impact
    imp = impact.assess(changes.change_request_for(args.change))
    print(impact.summary_text(imp))
    return 0


def cmd_change(args) -> int:
    from . import changes
    try:
        rec = changes.implement(changes.change_request_for(args.change), workers=args.workers, approve=args.approve)
    except changes.ChangeRefused as exc:
        print(f"REFUSED: {exc}")
        return 2
    _p({k: rec[k] for k in ("change_id", "change_order", "status", "timing_s")} |
       {"result": {k: v for k, v in rec["result"].items() if k not in ("redlines", "rows", "versions")}})
    return 0


def cmd_approve_change(args) -> int:
    from . import changes
    rec = changes.approve_change(args.change)
    print(f"{args.change}: {rec['status']}")
    return 0


def cmd_redline(args) -> int:
    from . import redline
    d = C.label_dir(args.variant)
    out = C.OUT / "changes" / "manual" / f"{args.variant}_{args.a}_{args.b}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    res = redline.compare(d / f"{args.a}.pdf", d / f"{args.a}.png", d / f"{args.b}.pdf", d / f"{args.b}.png",
                          out_png=out, out_json=out.with_suffix(".json"), title=f"Redline - {args.variant}",
                          subtitle=f"{args.a} vs {args.b}", labels=(args.a, args.b))
    print(f"{len(res['changes'])} change(s) -> {out}")
    for ch in res["changes"]:
        print(f"  {ch['n']}: {ch['kinds']} {ch['items'][:2]}")
    return 0


def cmd_translate_qa(args) -> int:
    from . import translate_qa
    r = translate_qa.run_file(args.file, explain=args.explain, provider=args.provider)
    C.write_json(C.REPORTS_OUT / f"translation_qa_{r['job']}.json", r)
    ledger.append("translation_qa", {"job": r["job"], "file": r["file"], "verdict": r["verdict"], "errors": r["errors"],
                                     "warnings": r["warnings"], "by_check": r["by_check"], "llm": r["llm"]},
                  actor={"type": "agent", "id": "Translate agent (QA rules)"})
    print(f"{r['job']}: {r['verdict']} - {r['errors']} error(s), {r['warnings']} warning(s) {r['by_check']} "
          f"({r['machine_ms']} ms)")
    for f in r["findings"]:
        print(f"  {f['id']:4s} {f['phrase_id']:17s} [{f['lang']}] {f['check']:13s} {f['severity']:7s} {f['message']}")
        if f.get("explanation"):
            print(f"        -> {f['explanation']}")
    return 0 if not r["errors"] else 3


def cmd_prompt(args) -> int:
    from . import prompt
    r = prompt.run(args.text, provider=args.provider, apply=args.apply, workers=args.workers)
    print(f"[{r['llm']['provider']} {r['llm']['latency_s']} s"
          + (f"; fallback: {r['llm']['fallback_reason']}" if r['llm']['fallback_reason'] else "") + "]")
    print(("ACCEPTED: " if r["accepted"] else "REFUSED: ") + r["reason"])
    if r.get("impact"):
        print(f"  impact: {r['impact']['variant_count']} variants {r['impact']['by_market']}")
    if r.get("outcome"):
        print(f"  outcome: {r['outcome']}")
    return 0 if r["accepted"] else 2


def cmd_regwatch(args) -> int:
    from . import regwatch
    ids = args.notice or [n["id"] for n in regwatch.list_notices()]
    for nid in ids:
        r = regwatch.process(nid, provider=args.provider)
        print(f"{nid} [{r['llm']['provider']} {r['llm']['latency_s']} s] {r['delta']['change_type']}: {r['proposal']}")
        if args.approve:
            regwatch.approve(nid)
            print("  approved by RA (simulated e-signature)")
        if args.implement and r["target"] and not r["target"].get("already_active"):
            from .changes import ChangeRefused
            try:
                rec = regwatch.implement(nid, workers=args.workers, approve_labels=args.approve_labels)
            except ChangeRefused as exc:
                print(f"  REFUSED: {exc}")
                return 2
            print(f"  implemented {rec['change_id']}: {rec['result']['verdicts']} in {rec['timing_s']['total']} s")
    return 0


def cmd_author(args) -> int:
    from . import authoring
    r = authoring.draft(args.request, provider=args.provider)
    print(f"{r['phrase_id']} drafted by {r['llm']['provider']} ({r['llm']['latency_s']} s): {r['text']['en']}")
    for lg, st in r["status"].items():
        print(f"  [{lg}] {r['text'][lg]}  -> {st}")
    return 0


def cmd_approve_phrase(args) -> int:
    from . import authoring
    ph = authoring.approve_source(args.phrase) if args.lang == "en" else authoring.approve_translation(args.phrase, args.lang)
    print(f"{args.phrase}: {ph['status']}")
    return 0


def cmd_preview_phrase(args) -> int:
    from . import authoring
    _p(authoring.preview(args.phrase, args.variant))
    return 0


def cmd_eval(args) -> int:
    from .eval import runner
    s = runner.run(seed=args.seed or (404 if args.dev else 20261230), per_class=args.per_class or (12 if args.dev else 90),
                   clean_lots=args.clean_lots or (2 if args.dev else 6), include_holdout=not (args.no_holdout or args.dev),
                   workers=args.workers, dev=args.dev, bench=not args.no_bench, reps=args.reps)
    cm, cl, g = s["critical_main"], s["clean"], s["gate"]
    if s["protocol"]["seed_used_before"]:
        print(f"NOTE: seed {s['protocol']['seed']} was used by an earlier logged run (out/eval/runs.jsonl)")
    print(f"{s['cases']['total']} labels ({s['run']['wall_s']} s): critical recall {cm['caught']}/{cm['n']} "
          f"(95% lower {cm['lower_95_one_sided']:.4f}); hold-out {s['holdout']['caught']}/{s['holdout']['n']}; "
          f"major {s['major']['caught']}/{s['major']['n']}; false alarms {cl['false_alarms']}/{cl['n_clean']} "
          f"(95% upper {cl['upper_95_one_sided']:.4f}); pooled gate at label level "
          f"{'met' if g.get('passed_label_level', g['passed']) else 'NOT MET'}, at artwork level "
          f"{'met' if g.get('passed_artwork_level') else 'NOT MET'} (in-distribution synthetic labels)")
    return 0


def cmd_demo_assets(args) -> int:
    from . import demo_assets
    _p(demo_assets.make_defective_eu_label())
    return 0


def register(sub) -> None:
    """Add the stage-2 sub-commands to the main parser."""
    def prov(p):
        p.add_argument("--provider", choices=["ollama", "gemini", "rules"], default=None,
                       help="LLM provider (default: LABELTWIN_LLM env or the llm-probe recommendation)")

    p = sub.add_parser("llm-probe")
    p.add_argument("--model", default=None)
    p.set_defaults(fn=cmd_llm_probe)
    p = sub.add_parser("impact")
    p.add_argument("--change", choices=["C1", "C2", "C3"], required=True)
    p.set_defaults(fn=cmd_impact)
    p = sub.add_parser("change")
    p.add_argument("change", choices=["C1", "C2", "C3"])
    p.add_argument("--approve", action="store_true", help="add simulated RA + QA e-signatures and release")
    p.add_argument("--workers", type=int, default=None)
    p.set_defaults(fn=cmd_change)
    p = sub.add_parser("approve-change", help="RA + QA e-signatures and release of an implemented change")
    p.add_argument("change", choices=["C1", "C2", "C3"])
    p.set_defaults(fn=cmd_approve_change)
    p = sub.add_parser("redline")
    p.add_argument("--variant", required=True)
    p.add_argument("--from", dest="a", default="v1")
    p.add_argument("--to", dest="b", default="v2")
    p.set_defaults(fn=cmd_redline)
    p = sub.add_parser("translate-qa")
    p.add_argument("--file", default=str(C.DATA / "demo_translations" / "TJ-2026-031_returned.yaml"))
    p.add_argument("--explain", action="store_true", help="add LLM explanations (rules stay authoritative)")
    prov(p)
    p.set_defaults(fn=cmd_translate_qa)
    p = sub.add_parser("prompt")
    p.add_argument("text")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--workers", type=int, default=None)
    prov(p)
    p.set_defaults(fn=cmd_prompt)
    p = sub.add_parser("regwatch")
    p.add_argument("--notice", nargs="*")
    p.add_argument("--approve", action="store_true")
    p.add_argument("--implement", action="store_true")
    p.add_argument("--approve-labels", action="store_true")
    p.add_argument("--workers", type=int, default=None)
    prov(p)
    p.set_defaults(fn=cmd_regwatch)
    p = sub.add_parser("author")
    p.add_argument("request")
    prov(p)
    p.set_defaults(fn=cmd_author)
    p = sub.add_parser("approve-phrase")
    p.add_argument("--phrase", required=True)
    p.add_argument("--lang", required=True)
    p.set_defaults(fn=cmd_approve_phrase)
    p = sub.add_parser("preview-phrase")
    p.add_argument("--phrase", required=True)
    p.add_argument("--variant", default="MTC-PB-3015_US_BOX")
    p.set_defaults(fn=cmd_preview_phrase)
    p = sub.add_parser("eval")
    p.add_argument("--dev", action="store_true", help="development run: other seed, small, no hold-out classes")
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--per-class", type=int, default=None)
    p.add_argument("--clean-lots", type=int, default=None)
    p.add_argument("--no-holdout", action="store_true")
    p.add_argument("--no-bench", action="store_true")
    p.add_argument("--reps", type=int, default=3, help="throughput benchmark repetitions (median + range)")
    p.add_argument("--workers", type=int, default=None)
    p.set_defaults(fn=cmd_eval)
    p = sub.add_parser("demo-assets")
    p.set_defaults(fn=cmd_demo_assets)
    p = sub.add_parser("showcase")
    p.add_argument("--approve", action="store_true", help="simulate RA/QA approvals and release")
    p.add_argument("--no-reset", action="store_true")
    p.add_argument("--workers", type=int, default=None)
    prov(p)
    from .showcase import cmd_showcase
    p.set_defaults(fn=cmd_showcase)


def timed(fn, *a, **k):
    t0 = time.perf_counter()
    r = fn(*a, **k)
    return r, round(time.perf_counter() - t0, 2)
