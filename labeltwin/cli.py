"""Command line interface: ``python -m labeltwin <command>``.

Commands
  build-graph     materialise the Label Knowledge Graph (out/graph/label_kg.json)
  compile         build the baseline v1 of variants without any label version (versions are immutable; new
                  versions only through an approved change); --proof = scratch print proof in out/proofs/
  verify          run the blind Verify agent on compiled artifacts
  approve         record a simulated e-signature (not Part 11 compliant) in the ledger
  ledger-verify   recompute the audit-ledger hash chain, compare it with the anchor file and check that
                  every e-signed label version on disk is the signed file
  demo-reset      wipe out/, compile + verify all 45 v1 labels, seed a simulated baseline approval
  gallery         contact sheet of one SKU across markets x pack levels (docs/)
  (stage 2)       llm-probe, impact, change, redline, translate-qa, prompt, regwatch, author,
                  approve-phrase, preview-phrase, eval, demo-assets, showcase - see cli_stage2.py
"""
from __future__ import annotations

import argparse
import shutil
import sys
import time

from . import config as C
from . import ledger, masterdata


def _variants(args, md) -> list[str]:
    if getattr(args, "variant", None):
        return args.variant
    vs = md.variants()
    if getattr(args, "market", None):
        vs = [v for v in vs if C.split_variant(v)[1] == args.market]
    if getattr(args, "pack", None):
        vs = [v for v in vs if C.split_variant(v)[2] == args.pack]
    return vs


def cmd_build_graph(args) -> int:
    from . import graph
    t0 = time.perf_counter()
    G = graph.build()
    path = graph.save(G)
    st = graph.stats(G)
    print(f"Label Knowledge Graph: {st['nodes']} nodes, {st['edges']} edges ({time.perf_counter() - t0:.2f} s) -> {path}")
    print("  node types:", st["node_types"])
    print("  edge types:", st["edge_types"])
    return 0


def cmd_compile(args) -> int:
    from . import pipeline
    md = masterdata.load()
    vs = _variants(args, md)
    if args.proof:
        for v in vs:
            r = pipeline.compile_proof(v, log_ledger=not args.no_ledger)
            print(f"proof {v}: {r['pdf']} (not a label version; scale {r['layout_scale']:.2f})")
        return 0
    if args.no_ledger:
        raise PermissionError("--no-ledger is only allowed with --proof: a label version is always recorded in the ledger")
    have = [v for v in vs if pipeline.existing_versions(v)]
    if have or args.version != "v1":
        raise PermissionError(f"{len(have) or len(vs)} variant(s) refused - the compile command builds only the initial v1 of "
                              "a variant without label versions; every later version is created by an approved change "
                              "(python -m labeltwin change ... / regwatch / prompt). Use --proof for a scratch print proof")
    res = pipeline.compile_all(vs, args.version, workers=args.workers, log_ledger=True, reason=args.reason)
    full = set(vs) == set(md.variants())
    C.write_json(C.REPORTS_OUT / (f"compile_{args.version}.json" if full else f"compile_{args.version}_subset.json"), res)
    scales = [r["layout_scale"] for r in res["results"]]
    print(f"compiled {res['count']} variant(s) as {args.version} in {res['wall_s']} s wall "
          f"({res['workers']} workers, {res['sum_cpu_ms'] / 1000:.1f} s CPU); layout scale min {min(scales):.2f}, "
          f"min font {min(r['min_font_pt'] for r in res['results']):.2f} pt")
    return 0


def cmd_verify(args) -> int:
    from . import verify
    md = masterdata.load()
    vs = _variants(args, md)
    s = verify.verify_all(vs, args.version, workers=args.workers, log_ledger=not args.no_ledger)
    print(f"verified {s['count']} label(s) [{args.version}] in {s['wall_s']} s wall, "
          f"{s['mean_ms_per_label']} ms/label: {s['verdicts']}")
    for r in s["results"]:
        if r["verdict"] != "PASS":
            print(f"  {r['variant_id']}: {r['verdict']} risk {r['risk_score']} - " +
                  "; ".join(f"{f['id']}: {f['message'][:90]}" for f in r["failed"][:4]))
    print(f"report -> {s['report_path']}")
    return 0 if s["verdicts"].get("FAIL", 0) == 0 else 2


def cmd_approve(args) -> int:
    md = masterdata.load()
    vs = _variants(args, md)
    hashes = {}
    for v in vs:
        bom = C.read_json(C.label_dir(v) / "label_bom.json")["versions"][args.version]
        hashes[v] = bom["artifacts"]["pdf_sha256"]
    rec = ledger.append("approved", {"variants": vs, "version": args.version, "change_id": args.change,
                                     "artifact_sha256": hashes, "decision": "approved", "note": args.note},
                        actor=ledger.e_signature(args.user, args.role, args.meaning))
    print(f"ledger #{rec['seq']} approved {len(vs)} variant(s) {args.version} by {args.user} ({args.role})")
    return 0


def cmd_ledger_verify(args) -> int:
    from pathlib import Path
    from . import integrity
    path = Path(args.path) if args.path else None
    res = ledger.verify_chain(path)
    a = res["anchors"]
    print(f"ledger {'INTACT' if res['ok'] else 'BROKEN'}: {res['count']} records, head {res['head'][:16]}..., "
          f"{a['count']} anchor(s) checked (last anchored record #{a['last_seq']})")
    for p in res["problems"][:10]:
        print(f"  record {p['index']}: {p['issue']}")
    art = {"ok": True}
    if path is None:
        art = integrity.verify_artifacts(ledger.read())
        print(f"released artifacts {'MATCH' if art['ok'] else 'MODIFIED'}: {art['checked']} e-signed label version(s) "
              f"compared with the files on disk")
        for p in art["problems"][:10]:
            print(f"  {p['issue']}")
    return 0 if res["ok"] and art["ok"] else 1


def cmd_gallery(args) -> int:
    """Contact sheet of one SKU across markets x pack levels (docs/label_gallery_<version>.png)."""
    from PIL import Image, ImageDraw, ImageFont
    scale, pad, cap = 0.45, 24, 44
    font = ImageFont.truetype(str(C.FONTS["bold"]), 26)
    tiles = {}
    for pk in C.PACK_LEVELS:
        for mk in C.MARKETS:
            im = Image.open(C.label_dir(f"{args.sku}_{mk}_{pk}") / f"{args.version}.png").convert("RGB")
            tiles[(pk, mk)] = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
    col_w = [max(tiles[(pk, mk)].width for pk in C.PACK_LEVELS) for mk in C.MARKETS]
    row_h = [max(tiles[(pk, mk)].height for mk in C.MARKETS) for pk in C.PACK_LEVELS]
    sheet = Image.new("RGB", (sum(col_w) + pad * 4, sum(row_h) + (pad + cap) * 3 + pad), (226, 231, 238))
    d = ImageDraw.Draw(sheet)
    y = pad
    for r, pk in enumerate(C.PACK_LEVELS):
        x = pad
        for c, mk in enumerate(C.MARKETS):
            d.text((x, y + 6), f"{mk} - {pk.lower()} label", fill=(15, 44, 76), font=font)
            sheet.paste(tiles[(pk, mk)], (x, y + cap))
            x += col_w[c] + pad
        y += row_h[r] + cap + pad
    out = C.ROOT / "docs" / f"label_gallery_{args.version}.png"
    out.parent.mkdir(exist_ok=True)
    sheet.save(out, optimize=True)
    print(f"gallery -> {out}")
    return 0


def cmd_demo_reset(args) -> int:
    from . import graph, pipeline, verify
    t0 = time.perf_counter()
    for sub in ("labels", "reports", "ledger", "state", "graph", "cache", "changes", "regwatch", "prompt",
                "authoring", "inspector", "proofs"):
        p = C.OUT / sub
        if p.exists():
            shutil.rmtree(p)
    ledger.append("demo_reset", {"note": "out/ wiped; baseline v1 rebuilt from master data and rule packs",
                                 "data": C.SYNTHETIC_NOTICE})
    md = masterdata.load({})
    vs = md.variants()
    comp = pipeline.compile_all(vs, "v1", workers=args.workers, reason="baseline v1 (ISO15223-1:2021 symbol pack)")
    C.write_json(C.REPORTS_OUT / "compile_v1.json", comp)
    ver = verify.verify_all(vs, "v1", workers=args.workers)
    if ver["verdicts"].get("FAIL", 0) == 0:
        hashes = {v: r["pdf_sha256"] for v, r in ((r["variant_id"], r) for r in comp["results"])}
        for user, role, meaning in (("RA reviewer (simulated)", "Regulatory Affairs", "Approved - regulatory content"),
                                    ("QA reviewer (simulated)", "Quality Assurance", "Approved for release")):
            ledger.append("approved", {"variants": vs, "version": "v1", "change_id": "BASELINE-V1",
                                       "artifact_sha256": hashes, "decision": "approved",
                                       "note": "demo seed: simulated baseline approval (no human action in this run)"},
                          actor=ledger.e_signature(user, role, meaning))
        ledger.append("released", {"variants": vs, "version": "v1", "change_id": "BASELINE-V1",
                                   "note": "demo seed: baseline labels released to production"})
    G = graph.build()
    graph.save(G)
    chain = ledger.verify_chain()
    total = time.perf_counter() - t0
    summary = {"compiled": comp["count"], "compile_wall_s": comp["wall_s"], "verify_wall_s": ver["wall_s"],
               "verdicts": ver["verdicts"], "graph": graph.stats(G), "ledger": {"ok": chain["ok"], "records": chain["count"]},
               "total_s": round(total, 2)}
    C.write_json(C.REPORTS_OUT / "demo_reset_summary.json", summary)
    print(f"demo-reset: {comp['count']} labels compiled in {comp['wall_s']} s, verified in {ver['wall_s']} s "
          f"-> {ver['verdicts']}; graph {summary['graph']['nodes']} nodes / {summary['graph']['edges']} edges; "
          f"ledger {'intact' if chain['ok'] else 'BROKEN'} ({chain['count']} records); total {total:.1f} s")
    return 0 if ver["verdicts"].get("FAIL", 0) == 0 else 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m labeltwin", description="LabelTwin - Labeling-as-Code PoC "
                                 "(synthetic demo data)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def sel(p):
        p.add_argument("--variant", nargs="*", help="variant id(s), e.g. MTC-PB-3015_EU_UNIT (default: all 45)")
        p.add_argument("--market", choices=list(C.MARKETS))
        p.add_argument("--pack", choices=list(C.PACK_LEVELS))
        p.add_argument("--version", default="v1")
        p.add_argument("--workers", type=int, default=None)

    sub.add_parser("build-graph").set_defaults(fn=cmd_build_graph)
    p = sub.add_parser("compile")
    sel(p)
    p.add_argument("--proof", action="store_true", help="scratch print proof in out/proofs/ (not a label version)")
    p.add_argument("--no-ledger", action="store_true", help="only with --proof")
    p.add_argument("--reason", default="manual compile")
    p.set_defaults(fn=cmd_compile)
    p = sub.add_parser("verify")
    sel(p)
    p.add_argument("--no-ledger", action="store_true")
    p.set_defaults(fn=cmd_verify)
    p = sub.add_parser("approve")
    sel(p)
    p.add_argument("--user", required=True)
    p.add_argument("--role", required=True)
    p.add_argument("--meaning", default="Approved for release")
    p.add_argument("--change", default=None)
    p.add_argument("--note", default="simulated e-signature (PoC)")
    p.set_defaults(fn=cmd_approve)
    p = sub.add_parser("ledger-verify")
    p.add_argument("--path", default=None, help="ledger file (default out/ledger/ledger.jsonl)")
    p.set_defaults(fn=cmd_ledger_verify)
    p = sub.add_parser("demo-reset")
    p.add_argument("--workers", type=int, default=None)
    p.set_defaults(fn=cmd_demo_reset)
    p = sub.add_parser("gallery")
    p.add_argument("--sku", default="MTC-PB-3015")
    p.add_argument("--version", default="v1")
    p.set_defaults(fn=cmd_gallery)
    p = sub.add_parser("release-packs", help="register the content sha256 of new rule-pack versions")
    p.set_defaults(fn=cmd_release_packs)
    from .cli_stage2 import register
    register(sub)
    args = ap.parse_args(argv)
    return _run(args)


def _run(args) -> int:
    """Run a command; a refused action prints 'REFUSED: <reason>' (exit 2) instead of a traceback."""
    from .layout import LayoutError
    from .changes import ChangeRefused
    from .compiler import CompileError
    from .ledger import LedgerError
    from .masterdata import PhraseLibraryConflict, PhraseNotApproved
    from .pipeline import VersionExists
    from .rules import RulePackIntegrityError
    from .translate_qa import InvalidJob
    try:
        return args.fn(args)
    except (PermissionError, ChangeRefused, PhraseNotApproved, PhraseLibraryConflict, CompileError, LayoutError,
            RulePackIntegrityError, LedgerError, InvalidJob, VersionExists) as exc:
        print(f"REFUSED: {exc}")
        return 2
    except (KeyError, FileNotFoundError) as exc:
        print(f"ERROR: {str(exc).strip(chr(39))}")
        return 2


def cmd_release_packs(args) -> int:
    from . import rules
    res = rules.register_releases()
    for pid, msg in res.items():
        print(f"  {pid:8s} {msg}")
    return 2 if any("REFUSED" in m for m in res.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
