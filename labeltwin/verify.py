"""Verify agent - BLIND label verification.

Inputs: the artifact only (PDF text layer + PNG pixels) plus master data (ERP, PLM, RIM,
organisations, phrase library, termbase, symbol library), the ACTIVE rule packs and the print
job ticket (variant + ERP batch/lot, as a work order would name them). The verifier never opens
LabelSpecs, Label-BOMs, ground truth or defect manifests: this module does not import the
compiler or the evaluation seeder and reads no file other than the artifact and master data.

Every applicable clause of the active packs becomes one check result with its clause reference,
evidence (bounding boxes, decoded data), severity and status; N/A clauses carry their written
justification. Output: JSON report, annotated PNG, overall verdict and a risk score.
"""
from __future__ import annotations

import os
import re
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import artifact as A
from . import badges, ledger, masterdata, vision
from . import config as C
from .checks import CHECKS, TEXT_CHECKS
from .evidence import Evidence
from .masterdata import PhraseNotApproved
from .rules import RuleEngine, load_active, resolve_symbol

SEV_POINTS = {"critical": 40, "major": 20, "minor": 5}
LEGEND_MAX = 14                  # failed checks listed under the annotated proof (then "+N more")
NO_TEXT = "not checked — raster without a text layer and no OCR engine (this check reads the label text)"
GREEN, RED, AMBER = (30, 158, 90), (214, 40, 40), (242, 107, 33)


def _glyphs_for(engine: RuleEngine, market: str) -> dict[str, str]:
    sp = engine.symbol_packs
    pack = engine.symbol_pack(market)
    return {et: resolve_symbol(sp, pack, sid)["glyph"] for et, sid in sp["element_symbols"].items()}


def _batch(art: A.Artifact, md, sku: str, barcodes, batch_hint: str | None) -> tuple[str | None, str, list[dict]]:
    """Which ERP batch must the artwork match? The job ticket's lot; else a known lot found on the label."""
    if batch_hint:
        if md.has_batch(sku, batch_hint):
            return batch_hint, "job ticket (work order lot)", []
        return None, "job ticket", [{"status": "fail", "message": f"job ticket lot {batch_hint} is not an ERP batch of {sku}"}]
    txt = art.full_text()
    known = [lot for lot in md.lots(sku) or [md.skus[sku].lot]
             if re.search(rf"(?<![A-Z0-9]){re.escape(lot)}(?![A-Z0-9])", txt)]
    enc = [dict(b.decoded.elements).get("10") for b in barcodes if b.decoded.elements]
    if known:
        lot = next((k for k in known if k in enc), known[0])
        return lot, "ERP batch found in the label text", []
    lot = next((e for e in enc if e and md.has_batch(sku, e)), None)
    if lot:
        return lot, "ERP batch found in the barcode", []
    return None, "not identified — checked against the current production lot", []


def identify(art: A.Artifact, md, barcodes, hint: str | None,
             batch_hint: str | None = None, hits=None) -> tuple[dict, list[dict]]:
    """Which variant (and batch) is this artwork? Job ticket hints and/or label text and barcode. A raster
    without text is assigned to the EU only by its pixels (CE marking / authorised-rep symbol); US and JP
    labels share the GTIN, so without text and without a job ticket the variant is not guessed."""
    notes = []
    m = re.search(r"LBL-PB-\d{4}-(US|EU|JP)-[UBS]", art.full_text())
    by_part = md.find_by_label_part(m.group(0)) if m else None
    by_gtin = None
    for b in barcodes:
        g = dict(b.decoded.elements).get("01") if b.decoded.elements else None
        if g and md.find_by_gtin(g):
            by_gtin = md.find_by_gtin(g)
            break
    vid = hint or by_part
    if vid is None and by_gtin:
        txt = art.full_text()
        if art.text_source == "none":
            if not {h.glyph for h in hits or []} & {"ce", "ec_rep", "eu_rep"}:
                raise ValueError("cannot identify the market of a raster label without a text layer (US and JP labels "
                                 "share the GTIN) — choose the variant in the print job ticket or upload the PDF")
            market = "EU"
        else:
            market = ("JP" if any(0x3040 <= ord(c) <= 0x30FF for c in txt) else
                      "US" if re.search(r"\bRx only\b", txt, re.I) else "EU")
        vid = C.variant_id(by_gtin[0], market, by_gtin[1])
    if vid is None:
        raise ValueError("cannot identify the label variant (no hint, no label control number, no known GTIN)")
    if hint and by_part and by_part != hint:
        notes.append({"status": "fail", "message": f"label control number belongs to {by_part}, job expects {hint}"})
    sku, market, pack = C.split_variant(vid)
    if by_gtin and (by_gtin[0] != sku or by_gtin[1] != pack):
        notes.append({"status": "fail", "message": f"barcode GTIN belongs to {by_gtin[0]} {by_gtin[1]}, label is {sku} {pack}"})
    method = "job variant hint" if hint else "label control number" if by_part else "GTIN + market cues"
    lot, how, bnotes = _batch(art, md, sku, barcodes, batch_hint)
    return {**md.variant_info(vid), "identified_by": method, "lot": lot, "batch_identified_by": how}, notes + bnotes


def verify(pdf: str | Path | None = None, png: str | Path | None = None, variant_hint: str | None = None,
           active: dict | None = None, annotate_to: str | Path | None = None, batch_hint: str | None = None,
           md=None) -> dict:
    """Verify one artifact from files. Returns the report dict (and writes an annotated PNG if asked)."""
    t0 = time.perf_counter()
    art = A.load(pdf, png)
    return verify_artifact(art, variant_hint, batch_hint, active, md, annotate_to, t0)


def verify_bytes(pdf: bytes | None, png: bytes | None, variant_hint: str | None = None, batch_hint: str | None = None,
                 active: dict | None = None, md=None, annotate_to: str | Path | None = None) -> dict:
    """Verify one artifact held in memory (evaluation harness, uploads). Inputs: bytes + job ticket."""
    t0 = time.perf_counter()
    art = A.load_bytes(pdf, png)
    return verify_artifact(art, variant_hint, batch_hint, active, md, annotate_to, t0)


def verify_artifact(art: A.Artifact, variant_hint: str | None = None, batch_hint: str | None = None,
                    active: dict | None = None, md=None, annotate_to: str | Path | None = None,
                    t0: float | None = None) -> dict:
    """Run every applicable clause of the active packs against one loaded artifact."""
    t0 = t0 or time.perf_counter()
    md = md or masterdata.load()
    engine = RuleEngine(md, active or load_active())
    t1 = time.perf_counter()
    barcodes = vision.decode_barcodes(art)
    hits = vision.detect_symbols(art, barcodes)
    t2 = time.perf_counter()
    v, id_notes = identify(art, md, barcodes, variant_hint, batch_hint, hits)
    ev = Evidence(art, hits, barcodes, md, v, _glyphs_for(engine, v["market"]))
    ev.engine_gs1 = engine.packs["GS1-UDI"].raw
    ev.symbol_pack = engine.symbol_pack(v["market"])
    ev.today = C.utc_today()            # the verification date ("now", UTC), used for transition windows
    req = engine.requirements(v["variant_id"])
    ev.accepted_rep = next((cl.params["accepted_symbol_versions"] for cl in req.applicable
                            if "authorised_rep" in cl.requires and "accepted_symbol_versions" in cl.params), {})
    for cl in req.applicable:                     # clause parameters reach the element finders
        for el in cl.requires:
            if cl.params:
                ev.clause_params.setdefault(el, {}).update(cl.params)
    results = []
    if id_notes:
        results.append({"id": "LABEL-IDENTITY", "ref": "job ticket / LS-001 4.6", "pack": "LS-001",
                        "title": "Artwork belongs to the variant and batch being verified", "kind": "identity",
                        "basis": "company policy", "status": "fail", "severity": "critical",
                        "message": "; ".join(n["message"] for n in id_notes), "evidence": []})
    for cl in req.applicable:
        if cl.requires:
            fs = [_scoped(ev.get(e), cl) for e in cl.requires]
            st = _combine([f.status for f in fs])
            msg = "; ".join(dict.fromkeys(f.message for f in fs if f.status != "pass")) or \
                "; ".join(dict.fromkeys(f.message for f in fs))
            results.append({"id": cl.id, "ref": cl.ref, "pack": f"{cl.pack}@{cl.pack_version}", "title": cl.title,
                            "kind": "requirement", "basis": cl.basis, "status": st, "severity": cl.severity,
                            "message": msg, "evidence": [f.to_dict() for f in fs]})
        if cl.check:
            fn = CHECKS.get(cl.check)
            if fn is None:
                st, msg, evs = "warn", f"check '{cl.check}' not implemented", []
            elif not ev.text_ok and cl.check in TEXT_CHECKS:
                st, msg, evs = "nc", NO_TEXT, []
            else:
                try:
                    st, msg, evs = fn(ev, cl.params)
                except (PhraseNotApproved, KeyError) as exc:     # inconsistent library: report, never crash
                    st, msg, evs = "fail", f"phrase library inconsistent — {exc}", []
            results.append({"id": cl.id, "ref": cl.ref, "pack": f"{cl.pack}@{cl.pack_version}", "title": cl.title,
                            "kind": "check", "check": cl.check, "basis": cl.basis, "status": st,
                            "severity": cl.severity, "message": msg, "evidence": evs})
    for cl, just in req.not_applicable:
        results.append({"id": cl.id, "ref": cl.ref, "pack": f"{cl.pack}@{cl.pack_version}", "title": cl.title,
                        "kind": "requirement", "basis": cl.basis, "status": "na", "severity": cl.severity,
                        "message": just, "evidence": []})
    t3 = time.perf_counter()
    report = _summarise(results, v, art, engine, hits, barcodes)
    report["timing_ms"] = {"load": round((t1 - t0) * 1000, 1), "vision": round((t2 - t1) * 1000, 1),
                           "checks": round((t3 - t2) * 1000, 1), "total": round((t3 - t0) * 1000, 1)}
    if annotate_to:
        annotate(art, report, hits, annotate_to)
    return report


def _combine(statuses: list[str]) -> str:
    """Clause status from its element findings: fail > not checked > warn > pass."""
    for st in ("fail", "nc", "warn"):
        if st in statuses:
            return st
    return "pass"


def _scoped(f, cl):
    """Clause-level view of an element finding. ``language_scope: any`` (MDR 23.2(b)): the identification
    details must be on the label - present in at least one of its languages; which languages a Member State
    requires is Art. 10(11) (language coverage), not 23.2(b)."""
    if cl.params.get("language_scope") != "any" or f.status != "fail" or "per_language" not in f.data:
        return f
    present = [lg for lg, ok in f.data["per_language"].items() if ok]
    if not present:
        return f
    missing = [lg for lg, ok in f.data["per_language"].items() if not ok]
    return type(f)(f.element, "pass", f"approved description present ({', '.join(lg.upper() for lg in present)}); "
                                      f"missing {'language' if len(missing) == 1 else 'languages'} "
                                      f"{', '.join(lg.upper() for lg in missing)} {'is' if len(missing) == 1 else 'are'} "
                                      "judged by the language-coverage clauses", f.bbox, f.data)


def _mdr_items(results, prefix: str) -> dict | None:
    items = [r for r in results if r["id"].startswith(prefix)]
    if not items:
        return None
    out = {"applicable": sum(1 for r in items if r["status"] != "na"),
           "applicable_passed": sum(1 for r in items if r["status"] == "pass"),
           "not_applicable_justified": sum(1 for r in items if r["status"] == "na")}
    nc = sum(1 for r in items if r["status"] == "nc")
    if nc:
        out["not_checked"] = nc
    return out


def _summarise(results, v, art, engine, hits, barcodes) -> dict:
    counts = {s: sum(1 for r in results if r["status"] == s) for s in ("pass", "fail", "warn", "na", "nc")}
    fails = [r for r in results if r["status"] == "fail"]
    score = sum(SEV_POINTS.get(r["severity"], 10) for r in fails)
    score += sum(3 for r in results if r["status"] == "warn")
    score += sum(2 for h in hits if h.score < 0.75)
    blocking = [r for r in fails if r["severity"] in ("critical", "major")]
    verdict = ("FAIL" if blocking else "INCONCLUSIVE" if counts["nc"] else
               "PASS WITH WARNINGS" if fails or counts["warn"] else "PASS")
    bases = sorted({r.get("basis", "regulation") for r in blocking})
    policy_only = bool(blocking) and all(b.startswith("company policy") for b in bases)
    note = None
    nc = f"{counts['nc']} {'check' if counts['nc'] == 1 else 'checks'}"     # plain plurals in the report text
    if policy_only and not counts["nc"]:
        note = "blocked by company policy only — no regulatory non-compliance found"
    elif policy_only:      # never claim "no regulatory non-compliance" when checks were not run
        note = (f"blocked by company policy; regulatory content INCONCLUSIVE — {nc} not run "
                "(no text layer) — upload the PDF")
    inconclusive = (f"raster without a text layer and no OCR engine: {counts['nc']} text-dependent "
                    f"{'check' if counts['nc'] == 1 else 'checks'} not run — "
                    "upload the PDF (or install OCR) for a complete verification") if counts["nc"] else None
    regulatory = ("non-compliance found" + (f" (verification incomplete: {nc} not run)"
                                            if counts["nc"] else "") if blocking and not policy_only else
                  f"INCONCLUSIVE — {nc} not run" if counts["nc"] else "no non-compliance found")
    return {
        "variant_id": v["variant_id"], "identified_by": v["identified_by"], "market": v["market"],
        "pack_level": v["pack_level"], "sku": v["sku"], "lot": v.get("lot"),
        "batch_identified_by": v.get("batch_identified_by"), "evaluated_on": C.utc_today().isoformat(),
        "artifact": {"pdf": _rel(art.pdf_path) if art.pdf_path else ("<in-memory>" if art.pdf_bytes else None),
                     "png": _rel(art.png_path) if art.png_path else None, "text_source": art.text_source,
                     "dpi": round(art.dpi, 1), "notes": art.notes,
                     "pdf_sha256": art.pdf_sha256, "png_sha256": art.png_sha256},
        "active_rule_packs": {p.pack_id: p.version for p in engine.packs_for_market(v["market"])},
        "active_rule_pack_sha256": {p.pack_id: p.sha256 for p in engine.packs_for_market(v["market"])},
        "active_symbol_pack": engine.symbol_pack(v["market"]),
        "verdict": verdict, "verdict_note": note, "inconclusive_reason": inconclusive, "blocking_basis": bases,
        "regulatory_status": regulatory, "policy_only": policy_only,
        "risk_score": min(100, score), "risk_partial": bool(counts["nc"]), "counts": counts,
        "hidden_text": [{"text": h["text"], "reason": h["reason"], "bbox_pt": [round(v, 1) for v in h["bbox"]]}
                        for h in art.hidden],
        "mdr_23_2": _mdr_items(results, "EU-MDR-23.2"), "mdr_23_3": _mdr_items(results, "EU-MDR-23.3"),
        "symbols_detected": [{"glyph": h.glyph, "score": h.score, "bbox_px": list(h.bbox_px),
                              "runner_up": h.runner_up, "family_margin": h.family_margin} for h in hits],
        "barcodes": [{"kind": b.kind, "hri": b.decoded.text_hri, "bbox_px": list(b.bbox_px),
                      "modules": b.modules} for b in barcodes],
        "checks": results,
        "blind": "verifier inputs: artifact (PDF text layer + PNG pixels), master data, active rule packs",
    }


def _rel(p):
    return os.path.relpath(p, C.ROOT).replace("\\", "/") if p else None


def _wrap_px(d: ImageDraw.ImageDraw, text: str, font, width: int, max_lines: int) -> list[str]:
    """Word-wrap to a pixel width; the last line is shortened with '...' if needed."""
    lines, cur = [], ""
    for w in text.split(" "):
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = "    " + w
    lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] += " ..."
    while d.textlength(lines[-1], font=font) > width and len(lines[-1]) > 8:
        lines[-1] = lines[-1][:-5] + " ..."
    return lines


def annotate(art: A.Artifact, report: dict, hits, out_path: str | Path, scale: float = 2 / 3) -> None:
    """Annotated proof: green = evidence found, red = failed check with numbered callouts and a
    legend listing each failed check with its clause reference."""
    img = Image.fromarray(art.gray).convert("RGB")
    W, H = img.size
    fails = [r for r in report["checks"] if r["status"] == "fail"]
    head, line_h = 64, 31
    try:
        f = ImageFont.truetype(str(C.FONTS["bold"]), 30)
        fs = ImageFont.truetype(str(C.FONTS["bold"]), 22)
        fr = ImageFont.truetype(str(C.FONTS["regular"]), 23)
    except OSError:
        f = fs = fr = ImageFont.load_default()
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    legend = []
    for n, r in enumerate(fails[:LEGEND_MAX], 1):
        b = r.get("basis", "")
        tag = f"{r['severity']}, {b.split(' (')[0]}" if b.startswith(("company", "harmonised", "risk")) else r["severity"]
        legend.append((r, _wrap_px(probe, f"{n}  [{tag}] {r['ref']} — {r['message']}", fr, W - 40, 3)))
    if len(fails) > LEGEND_MAX:
        more = len(fails) - LEGEND_MAX
        legend.append(({"severity": "minor"}, [f"+ {more} more failed {'check' if more == 1 else 'checks'} — see the JSON report"]))
    foot = 0 if not fails else 24 + line_h * sum(len(ls) for _, ls in legend)
    canvas = Image.new("RGB", (W, H + head + foot), "white")
    canvas.paste(img, (0, head))
    d = ImageDraw.Draw(canvas)
    k = art.k

    def box(bb, col, w):
        x0, y0, x1, y1 = (v * k for v in bb)
        d.rectangle([x0 - 3, y0 - 3 + head, x1 + 3, y1 + 3 + head], outline=col, width=w)

    for r in report["checks"]:
        for e in r["evidence"]:
            if e.get("bbox_pt") and e.get("status", r["status"]) == "pass":
                box(e["bbox_pt"], GREEN, 3)
    marks: dict[tuple, list[int]] = {}
    for n, r in enumerate(fails, 1):
        bbs = [e["bbox_pt"] for e in r["evidence"] if e.get("bbox_pt") and e.get("status", "fail") != "pass"]
        for bb in bbs[:6]:
            box(bb, RED, 5)
            marks.setdefault(tuple(round(v, 1) for v in bb), []).append(n)
    # numbered badges next to their boxes where they cover the least label ink (never on top of the text)
    ink = np.zeros((H + head, W), bool)
    ink[head:head + H] = art.gray < vision.INK
    boxes_px = {bb: (bb[0] * k - 3, bb[1] * k - 3 + head, bb[2] * k + 3, bb[3] * k + 3 + head) for bb in marks}
    taken: list[tuple] = []
    for bb, ns in sorted(marks.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        label = ",".join(str(n) for n in ns[:4])
        w, h = 18 + 14 * len(label), 34
        bx = boxes_px[bb]
        x, y = badges.place(ink, bx, w, h, taken, [o for b2, o in boxes_px.items() if b2 != bb])
        y = max(y, head - 2) if y < head else y
        taken.append((x, y, x + w, y + h))
        d.rounded_rectangle([x, y, x + w, y + h], radius=16, fill=RED, outline="white", width=2)
        d.text((x + w / 2, y + h / 2), label, fill="white", font=fs, anchor="mm")
    policy_only = bool(report.get("policy_only", report.get("verdict_note")))
    inconclusive = report["verdict"] == "INCONCLUSIVE" or bool(report["counts"].get("nc"))
    col = (GREEN if report["verdict"] == "PASS" else AMBER if report["verdict"].startswith("PASS") or policy_only
           or report["verdict"] == "INCONCLUSIVE" else RED)
    d.rectangle([0, 0, W, head - 6], fill=col)
    c = report["counts"]
    verdict = report["verdict"] + (" (company policy)" if policy_only else "") + \
        (" + regulatory INCONCLUSIVE" if inconclusive and report["verdict"] == "FAIL" else "")
    title = (f"{report['variant_id']}  |  {verdict}  |  risk {report['risk_score']}"
             + (" (partial)" if report.get("risk_partial") else "") + "  |  "
             f"pass {c['pass']}  fail {c['fail']}  warn {c['warn']}  n/a {c['na']}"
             + (f"  not checked {c.get('nc', 0)}" if c.get("nc") else ""))
    for size in (30, 26, 22, 19):
        try:
            f = ImageFont.truetype(str(C.FONTS["bold"]), size)
        except OSError:
            break
        if d.textlength(title, font=f) <= W - 32:
            break
    d.text((16, (head - 6) / 2), title, fill="white", font=f, anchor="lm")
    y = H + head + 14
    try:
        fj = ImageFont.truetype(str(C.FONTS["ja"]), 23)       # CJK-capable legend font for JP messages
    except OSError:
        fj = fr
    for r, lines in legend:
        for ln in lines:
            cjk = any(0x3000 <= ord(ch) <= 0x9FFF or 0xFF00 <= ord(ch) <= 0xFFEF for ch in ln)
            d.text((20, y), ln, fill=RED if r["severity"] != "minor" else AMBER, font=fj if cjk else fr)
            y += line_h
    if scale != 1:
        canvas = canvas.resize((int(canvas.width * scale), int(canvas.height * scale)), Image.LANCZOS)
    canvas.save(out_path, optimize=True)


def verify_variant(vid: str, version: str = "v1", write: bool = True) -> dict:
    d = C.label_dir(vid)
    lot = masterdata.load().skus[C.split_variant(vid)[0]].lot      # artwork proofs carry the current lot
    rep = verify(d / f"{version}.pdf", d / f"{version}.png", variant_hint=vid, batch_hint=lot,
                 annotate_to=(d / f"{version}_verify.png") if write else None)
    rep["label_version"] = version
    if write:
        C.write_json(d / f"{version}_verify.json", rep)
    return rep


def _worker(args):
    vid, version = args
    rep = verify_variant(vid, version)
    return {k: rep[k] for k in ("variant_id", "verdict", "risk_score", "counts", "timing_ms", "mdr_23_2")} | {
        "failed": [{"id": r["id"], "severity": r["severity"], "message": r["message"]}
                   for r in rep["checks"] if r["status"] == "fail"],
        "report_sha256": C.sha256_obj(rep), "symbols": len(rep["symbols_detected"])}


def verify_all(variants: list[str], version: str = "v1", workers: int | None = None, log_ledger: bool = True) -> dict:
    t0 = time.perf_counter()
    args = [(v, version) for v in variants]
    workers = workers or min(len(args), max(1, (os.cpu_count() or 2) - 2), 16)
    if workers > 1 and len(args) > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            rows = list(ex.map(_worker, args))
    else:
        rows = [_worker(a) for a in args]
    wall = time.perf_counter() - t0
    if log_ledger:
        for r in rows:
            ledger.append("verify", {"variant_id": r["variant_id"], "version": version, "verdict": r["verdict"],
                                     "risk_score": r["risk_score"], "report_sha256": r["report_sha256"],
                                     "failed_checks": [f["id"] for f in r["failed"]]},
                          actor={"type": "agent", "id": "Verify agent (blind)"})
    summary = {"version": version, "count": len(rows),
               "verdicts": {v: sum(1 for r in rows if r["verdict"] == v) for v in ("PASS", "PASS WITH WARNINGS", "FAIL")},
               "wall_s": round(wall, 2), "workers": workers,
               "mean_ms_per_label": round(sum(r["timing_ms"]["total"] for r in rows) / max(len(rows), 1), 1),
               "results": rows}
    full = set(variants) == set(masterdata.load().variants())
    summary["scope"] = "all variants" if full else "subset"
    summary["report_path"] = str(C.REPORTS_OUT / (f"verify_{version}.json" if full else f"verify_{version}_subset.json"))
    C.write_json(summary["report_path"], summary)   # a subset run never overwrites the full-portfolio report
    return summary
