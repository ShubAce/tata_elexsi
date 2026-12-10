"""Translation QA - a returned translation job is checked by rules before any linguist signs.

The rules are authoritative (:mod:`labeltwin.translate_qa`: termbase, missing / untranslated, placeholders, locale
number format, script, punctuation, whitespace, register and fit in the real template at minimum type size). An
LLM may only explain a finding for the linguist; it never changes a finding. Change C3 (CO-0003) compiles the
linguist-corrected job into the 15 box labels, then RA + QA release it (simulated e-signatures).

GET  /api/translation-qa/jobs            demo jobs (with their verdict), termbase meta, the checks the rules run
GET  /api/translation-qa/qa?job=KEY      QA view: verdict, phrase x language matrix (text with marked defects),
                                         findings, findings by check, termbase findings, term usage
POST /api/translation-qa/upload          check an uploaded YAML job (multipart ``file``); 422 if not a job file
GET  /api/translation-qa/termbase        approved term per language + known non-approved variants
POST /api/translation-qa/explain         {job, provider} -> background job: plain-language explanations (LLM)
GET  /api/translation-qa/c3              change C3: change order, QA gate, impact, result + label URLs, signatures
POST /api/translation-qa/c3/implement    background job: implement C3 (cockpit.jobs implement-change C3)
POST /api/translation-qa/c3/approve      RA + QA e-signatures (simulated) -> C3 released
"""
from __future__ import annotations

import hashlib
import re
import threading
import unicodedata
from collections import OrderedDict
from typing import Any

import yaml
from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import BaseModel

from labeltwin import config as C
from labeltwin import llm, masterdata, state, translate_qa

from .. import core, jobs

router = APIRouter(prefix="/api/translation-qa", tags=["translation-qa"])

DEMO_DIR = C.DATA / "demo_translations"
DEMO: dict[str, dict[str, str]] = {
    "returned": {"label": "Vendor return", "hint": "as received from the agency", "file": "TJ-2026-031_returned.yaml"},
    "corrected": {"label": "Linguist-corrected", "hint": "after linguist review", "file": "TJ-2026-031_corrected.yaml"},
}
CHECKS = (  # (engine check id, label, what the rule checks) - the order the engine runs them
    ("missing", "Missing", "a translation exists for every requested language"),
    ("untranslated", "Untranslated", "the target is not (largely) the English source"),
    ("placeholder", "Placeholder", "every {placeholder} kept exactly as in the source; no hard-coded values"),
    ("style", "Register", "Japanese label warnings use the regulatory imperative 「〜しないこと。」"),
    ("termbase", "Termbase", "approved term used; known non-approved variants absent"),
    ("number_format", "Number format", "decimal comma for de / fr / it / es, decimal point for en / ja"),
    ("script", "Script", "a Japanese target is written in Japanese"),
    ("punctuation", "Punctuation", "the terminal full stop of the source is kept"),
    ("whitespace", "Whitespace", "no leading, trailing or double spaces"),
    ("overflow", "Fit", "fits its template slot at the minimum type size, measured with the real fonts"),
)
CHECK_LABEL = {c: lbl for c, lbl, _ in CHECKS}
CHECK_ORDER = {c: i for i, (c, _, _) in enumerate(CHECKS)}
LANGS = {"en": ("English", "English"), "de": ("German", "Deutsch"), "fr": ("French", "Français"),
         "it": ("Italian", "Italiano"), "es": ("Spanish", "Español"), "ja": ("Japanese", "日本語")}
LANG_ORDER = ("en", "de", "fr", "it", "es", "ja")
SLOTS = {"lang_row": "Language block · EU box label", "symbol_caption": "Symbol caption · box label"}
FLAG_CHECKS = ("untranslated", "script", "style")      # findings about the whole text, not a span of it
FEATURED = "MTC-PB-3015_EU_BOX"                          # the variant whose label the C3 result shows first
MAX_UPLOAD = 512 * 1024
EXPECTED = ("job: <id>, target_langs: [de, fr, ...], phrases: {<phrase id>: {source: <English>, "
            "target: {<lang>: <text>}}} — the structure of data/demo_translations/*.yaml")

PH = translate_qa.PH_RX
_RX_BAD = re.compile(r"non-approved term '(.+?)' \(")
_RX_NOT_USED = re.compile(r"approved term '(.+?)' \(")
_RX_TID = re.compile(r"\b(TB-[\w.-]+)\)")
_RX_NUM = re.compile(r"^'(.+?)' uses")
_RX_LINES = re.compile(r"needs (\d+) lines")
_RX_ALLOWS = re.compile(r"allows (\d+)")
_RX_VS = re.compile(r"vs (\d+) for the source")

_LOCK = threading.RLock()
_VIEWS: "OrderedDict[str, dict]" = OrderedDict()     # text sha | termbase signature -> view (never mutated)
_UPLOADS: "OrderedDict[str, dict]" = OrderedDict()   # upload key -> {name, text}
_EXPLAINED: dict[str, dict] = {}                     # text sha -> latest explanations (+ provenance)


# ----------------------------------------------------------------------------- helpers
def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _lang(code: str) -> dict:
    name, native = LANGS.get(code, (code.upper(), code))
    return {"code": code, "name": name, "native": native}


def _cjk(text: str) -> bool:
    return any(0x3040 <= ord(c) <= 0x9FFF for c in text)


def _find_term(term: str | None, text: str) -> list[tuple[int, int]]:
    """Spans of a termbase term in a text (same matching as the engine: whole words, case-insensitive; CJK as is)."""
    if not term or not text:
        return []
    if _cjk(term):
        out, i = [], text.find(term)
        while i >= 0:
            out.append((i, i + len(term)))
            i = text.find(term, i + len(term))
        return out
    rx = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)
    return [(m.start(), m.end()) for m in rx.finditer(text)]


def _case_like(found: str, repl: str) -> str:
    """Keep a sentence-initial capital: 'Catéter de globo' -> 'Catéter balón', not 'catéter balón'."""
    return repl[:1].upper() + repl[1:] if found[:1].isupper() and repl[:1].islower() else repl


def _plain(text: str, out: list[dict]) -> None:
    """Plain text -> text and placeholder segments."""
    i = 0
    for m in PH.finditer(text):
        if m.start() > i:
            out.append({"text": text[i:m.start()], "kind": "text"})
        out.append({"text": m.group(0), "kind": "ph"})
        i = m.end()
    if i < len(text):
        out.append({"text": text[i:], "kind": "text"})


def _segments(text: str, marks: list[dict]) -> list[dict]:
    """Text split into renderable segments: plain text, {placeholder} tokens and marked spans (defects)."""
    out: list[dict] = []
    pos = 0
    for m in sorted(marks, key=lambda x: (x["start"], x["end"])):
        if m["start"] < pos:                    # overlapping marks: the first one wins
            continue
        _plain(text[pos:m["start"]], out)
        seg = {"text": text[m["start"]:m["end"]], "kind": m["kind"], "finding": m["finding"], "check": m["check"]}
        if m.get("insert") is not None:
            seg["insert"] = m["insert"]
        out.append(seg)
        pos = m["end"]
    _plain(text[pos:], out)
    return out


def _apply(text: str, marks: list[dict]) -> tuple[str, list[dict]]:
    """Apply every mark that carries a replacement; returns the new text and its segments (replacements as 'fix')."""
    parts: list[str] = []
    segs: list[dict] = []
    pos = 0
    for m in sorted(marks, key=lambda x: (x["start"], x["end"])):
        if m["start"] < pos or m.get("insert") is None:
            continue
        parts.append(text[pos:m["start"]])
        _plain(text[pos:m["start"]], segs)
        parts.append(m["insert"])
        if m["insert"]:
            segs.append({"text": m["insert"], "kind": "fix", "finding": m["finding"], "check": m["check"]})
        pos = m["end"]
    parts.append(text[pos:])
    _plain(text[pos:], segs)
    return "".join(parts), segs


def _marks(src: str, text: str, lang: str, finds: list[dict], md) -> tuple[list[dict], list[dict], bool, dict | None]:
    """Where each finding points in the target (and source) text, whether every finding of the cell has a
    mechanical fix from the rules (termbase term, number format, renamed placeholder, spaces, full stop), and the
    fit measurement of an overflow finding."""
    tm: list[dict] = []
    sm: list[dict] = []
    fixable = bool(finds) and bool(text.strip())
    overflow = None
    ps, pt = PH.findall(src), PH.findall(text)
    miss, extra = sorted(set(ps) - set(pt)), sorted(set(pt) - set(ps))
    rename = len(miss) == 1 and len(extra) == 1
    hard_coded = any(f["check"] == "placeholder" for f in finds) and bool(miss) and not extra
    for f in finds:
        chk, msg, fid = f["check"], f["message"], f["id"]
        base = {"finding": fid, "check": chk}
        if chk == "termbase":
            tid = (_RX_TID.search(msg) or [None, None])[1]
            term = md.termbase.get(tid, {}) if tid else {}
            bad = _RX_BAD.search(msg)
            if bad:
                approved = term.get("approved", {}).get(lang)
                spans = _find_term(bad.group(1), text)
                for s, e in spans:
                    tm.append({**base, "start": s, "end": e, "kind": "bad",
                               "insert": _case_like(text[s:e], approved) if approved else None})
                fixable = fixable and bool(spans) and bool(approved)
            else:                                # approved term not used: point at the term in the source
                for s, e in _find_term(term.get("approved", {}).get("en"), src):
                    sm.append({**base, "start": s, "end": e, "kind": "need"})
                fixable = False
        elif chk == "placeholder":
            for name in extra:
                for m in re.finditer(re.escape("{" + name + "}"), text):
                    tm.append({**base, "start": m.start(), "end": m.end(), "kind": "ph_bad",
                               "insert": "{" + miss[0] + "}" if rename else None})
            for name in miss:
                for m in re.finditer(re.escape("{" + name + "}"), src):
                    sm.append({**base, "start": m.start(), "end": m.end(), "kind": "ph_missing"})
            fixable = fixable and rename
        elif chk == "number_format":
            num = _RX_NUM.search(msg)
            if num:
                rx = re.compile(r"(?<![\w{.,])" + re.escape(num.group(1)) + r"(?![\w}])")
                for m in rx.finditer(text):
                    tm.append({**base, "start": m.start(), "end": m.end(), "kind": "bad",
                               "insert": None if hard_coded else f.get("suggestion")})
            fixable = fixable and bool(num) and not hard_coded
        elif chk == "whitespace":
            for m in re.finditer(r"^\s+|\s+$| {2,}", text):
                inner = m.start() > 0 and m.end() < len(text)
                tm.append({**base, "start": m.start(), "end": m.end(), "kind": "ws", "insert": " " if inner else ""})
        elif chk == "punctuation":
            end = len(text.rstrip())
            tm.append({**base, "start": end, "end": end, "kind": "ins", "insert": "。" if lang == "ja" else "."})
        elif chk == "overflow":
            n, a, v = _RX_LINES.search(msg), _RX_ALLOWS.search(msg), _RX_VS.search(msg)
            overflow = {"needed": int(n.group(1)) if n else None, "allowed": int(a.group(1)) if a else None,
                        "source": int(v.group(1)) if v else None, "severity": f["severity"], "message": msg}
            fixable = False
        else:                                    # missing, untranslated, script, register: a linguist rewrites it
            fixable = False
    return tm, sm, fixable, overflow


def _status(errors: int, warnings: int) -> str:
    return "error" if errors else "warning" if warnings else "pass"


def _requested(doc: dict, entry: dict) -> list[str]:
    """Languages a phrase is checked in - the engine's rule (translate_qa.run_job)."""
    targets = entry.get("target") or {}
    return list(entry.get("langs") or (doc["target_langs"] if entry.get("complete", True) else list(targets)))


# ----------------------------------------------------------------------------- the QA view
def _build(doc: dict, sha: str) -> dict:
    """Run the rules on a translation-job document (exactly as screens/6 does) and shape the result for the page."""
    res = translate_qa.run_job(doc)
    md = masterdata.load()
    job_id = doc["job"]
    by_cell: dict[tuple[str, str], list[dict]] = {}
    for f in res["findings"]:
        by_cell.setdefault((f["phrase_id"], f["lang"]), []).append(f)

    cols = list(doc["target_langs"])
    for entry in doc["phrases"].values():
        cols += [lg for lg in _requested(doc, entry) if lg not in cols]

    phrases, cells = [], []
    for pid, entry in doc["phrases"].items():
        src = entry["source"]
        targets = entry.get("target") or {}
        req = _requested(doc, entry)
        p_err = p_warn = 0
        for lg in cols:
            if lg not in req:
                cells.append({"phrase_id": pid, "lang": lg, "status": "na"})
                continue
            finds = by_cell.get((pid, lg), [])
            raw = targets.get(lg)
            text = "" if raw is None else str(raw)
            err = sum(1 for f in finds if f["severity"] == "error")
            warn = len(finds) - err
            p_err, p_warn = p_err + err, p_warn + warn
            tm, sm, fixable, overflow = _marks(src, text, lg, finds, md)
            cell: dict[str, Any] = {
                "phrase_id": pid, "lang": lg, "status": _status(err, warn), "errors": err, "warnings": warn,
                "checks": sorted({f["check"] for f in finds}, key=lambda c: CHECK_ORDER.get(c, 99)),
                "finding_ids": [f["id"] for f in finds], "text": text, "missing": not text.strip(),
                "flag": next((f["check"] for f in finds if f["check"] in FLAG_CHECKS), None),
                "segments": _segments(text, tm), "source_segments": _segments(src, sm),
                "overflow": overflow, "fixed": None}
            if fixable:
                fixed, segs = _apply(text, tm)
                again = translate_qa.check_phrase(pid, entry, lg, fixed, md, job_id)
                cell["fixed"] = {"text": fixed, "segments": segs,
                                 "recheck": _status(sum(1 for r in again if r["severity"] == "error"),
                                                    sum(1 for r in again if r["severity"] != "error")),
                                 "remaining": [CHECK_LABEL.get(r["check"], r["check"]) for r in again]}
            cells.append(cell)
        phrases.append({"id": pid, "version": entry.get("version"), "slot": entry.get("slot"),
                        "slot_label": SLOTS.get(entry.get("slot"), entry.get("slot") or "slot not given"),
                        "source": src, "segments": _segments(src, []), "langs": req,
                        "errors": p_err, "warnings": p_warn, "status": _status(p_err, p_warn)})

    languages = []
    for lg in cols:
        lc = [c for c in cells if c["lang"] == lg and c["status"] != "na"]
        e, w = sum(c["errors"] for c in lc), sum(c["warnings"] for c in lc)
        languages.append({**_lang(lg), "pairs": len(lc), "errors": e, "warnings": w,
                          "pairs_blocked": sum(1 for c in lc if c["errors"]), "status": _status(e, w) if lc else "na"})

    counts: dict[str, list[int]] = {}
    for f in res["findings"]:
        counts.setdefault(f["check"], [0, 0])[0 if f["severity"] == "error" else 1] += 1
    rules = {c: r for c, _, r in CHECKS}
    by_check = [{"check": c, "label": CHECK_LABEL.get(c, c), "rule": rules.get(c, ""), "count": sum(counts.get(c, [0, 0])),
                 "errors": counts.get(c, [0, 0])[0], "warnings": counts.get(c, [0, 0])[1]}
                for c in list(CHECK_LABEL) + [x for x in counts if x not in CHECK_LABEL]]
    by_check.sort(key=lambda x: (-x["count"], CHECK_ORDER.get(x["check"], 99)))

    cell_of = {(c["phrase_id"], c["lang"]): c for c in cells}
    findings = [{"id": f["id"], "phrase_id": f["phrase_id"], "lang": f["lang"], "check": f["check"],
                 "check_label": CHECK_LABEL.get(f["check"], f["check"]), "severity": f["severity"],
                 "message": f["message"], "suggestion": f.get("suggestion"), "source": f["source"],
                 "target": f["target"]} for f in res["findings"]]

    termbase_findings = []
    for f in res["findings"]:
        if f["check"] != "termbase":
            continue
        tid = (_RX_TID.search(f["message"]) or [None, None])[1]
        term = md.termbase.get(tid, {}) if tid else {}
        bad = _RX_BAD.search(f["message"])
        nu = None if bad else _RX_NOT_USED.search(f["message"])
        cell = cell_of[(f["phrase_id"], f["lang"])]
        termbase_findings.append({
            "finding_id": f["id"], "phrase_id": f["phrase_id"], "lang": f["lang"], "term_id": tid,
            "concept": term.get("concept"), "kind": "non_approved" if bad else "not_used",
            "non_approved": bad.group(1) if bad else None,
            "approved": term.get("approved", {}).get(f["lang"]) or (nu.group(1) if nu else None),
            "approved_all": [{**_lang(lg), "term": term["approved"][lg]} for lg in LANG_ORDER
                             if lg in term.get("approved", {})],
            "forbidden": list(term.get("forbidden", {}).get(f["lang"], [])), "message": f["message"],
            "suggestion": f.get("suggestion"), "source_segments": cell["source_segments"],
            "segments": cell["segments"], "fixed": cell["fixed"]})

    term_usage = []
    for tid, term in md.termbase.items():
        en = term.get("approved", {}).get("en")
        uses = [pid for pid, e in doc["phrases"].items() if _find_term(en, e["source"])]
        if not uses:
            continue
        langs = {}
        for lg in cols:
            states = []
            for pid in uses:
                c = cell_of.get((pid, lg))
                if not c or c["status"] == "na":
                    continue
                flagged = any(f["check"] == "termbase" and tid in f["message"] for f in by_cell.get((pid, lg), []))
                states.append("missing" if c["missing"] else "issue" if flagged else
                              "ok" if _find_term(term.get("approved", {}).get(lg), c["text"]) else "unchecked")
            if states:
                langs[lg] = next((s for s in ("issue", "missing", "unchecked") if s in states), "ok")
        term_usage.append({"term_id": tid, "concept": term.get("concept"), "en": en, "phrases": uses,
                           "approved": {lg: term["approved"][lg] for lg in term.get("approved", {})}, "langs": langs})

    word, _, note = res["verdict"].partition(" - ")
    verdict_note = (f"Fix {res['errors']} error{'s' if res['errors'] != 1 else ''} before linguist approval"
                    if res["errors"] else
                    f"{res['warnings']} warning{'s' if res['warnings'] != 1 else ''} to review — nothing blocks approval"
                    if res["warnings"] else "Every phrase passed every check — ready for linguist e-signatures")
    return {"sha": sha, "job": job_id, "change_order": res.get("change_order"), "vendor": res.get("vendor"),
            "returned_on": str(doc.get("returned_on")) if doc.get("returned_on") else None,
            "source_lang": doc.get("source_lang", "en"), "target_langs": list(doc["target_langs"]),
            "verdict": word.strip(), "verdict_full": res["verdict"], "verdict_note": verdict_note,
            "engine_note": note or None, "errors": res["errors"], "warnings": res["warnings"],
            "findings_count": len(findings), "languages_with_errors": res["languages_with_errors"],
            "pairs_checked": res["pairs_checked"], "phrases_count": res["phrases"], "machine_ms": res["machine_ms"],
            "checks_run": len(CHECKS), "languages": languages, "phrases": phrases, "cells": cells,
            "findings": findings, "by_check": by_check, "termbase_findings": termbase_findings,
            "term_usage": term_usage}


def _parse(text: str) -> dict:
    """YAML text -> translation-job document, or InvalidJob with a readable reason."""
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" (line {mark.line + 1})" if mark is not None else ""
        why = getattr(exc, "problem", None) or str(exc).splitlines()[0]
        raise translate_qa.InvalidJob(f"not valid YAML{where}: {why}") from None
    problems = translate_qa.job_errors(doc)
    if problems:
        raise translate_qa.InvalidJob("; ".join(problems))
    return doc


def _view_of(text: str) -> dict:
    """Cached QA view of a YAML text (keyed on the text and the termbase file)."""
    sha = _sha(text)
    key = f"{sha}|{core.file_sig(C.PHRASES / 'termbase.yaml')}"
    with _LOCK:
        hit = _VIEWS.get(key)
        if hit is None:
            hit = _build(_parse(text), sha)
            _VIEWS[key] = hit
            while len(_VIEWS) > 24:
                _VIEWS.popitem(last=False)
        else:
            _VIEWS.move_to_end(key)
        return hit


def _source(key: str) -> tuple[str, str, str | None]:
    """(label, YAML text, project-relative file) of a job key: a demo job or an upload of this session."""
    if key in DEMO:
        p = DEMO_DIR / DEMO[key]["file"]
        return DEMO[key]["label"], p.read_text(encoding="utf-8"), core.rel(p)
    up = _UPLOADS.get(key)
    if up:
        return up["name"], up["text"], None
    raise HTTPException(404, {"message": f"Unknown translation job '{key}' — choose a demo job or upload the file again.",
                              "unknown_job": key})


def _page(key: str) -> dict:
    label, text, file = _source(key)
    view = _view_of(text)
    return {**view, "key": key, "label": label, "file": file, "upload": key not in DEMO,
            "explained": _EXPLAINED.get(view["sha"])}


# ----------------------------------------------------------------------------- routes: QA
@router.get("/jobs")
def list_jobs() -> dict:
    """The demo translation jobs (with their verdict), the termbase in force and the checks the rules run."""
    out = []
    for key, d in DEMO.items():
        v = _page(key)
        out.append({"key": key, "label": d["label"], "hint": d["hint"], "file": v["file"], "job": v["job"],
                    "vendor": v["vendor"], "returned_on": v["returned_on"], "verdict": v["verdict"],
                    "errors": v["errors"], "warnings": v["warnings"], "pairs": v["pairs_checked"],
                    "phrases": v["phrases_count"]})
    md = masterdata.load()
    meta = md.termbase_meta
    return {"jobs": out,
            "termbase": {"id": meta.get("termbase_id"), "version": meta.get("version"),
                         "effective_from": str(meta.get("effective_from") or ""), "terms": len(md.termbase)},
            "checks": [{"check": c, "label": lbl, "rule": r} for c, lbl, r in CHECKS],
            "expected": EXPECTED}


@router.get("/qa")
def qa(job: str = Query("returned", description="returned | corrected | upload-<sha>")) -> dict:
    """Translation QA of one job: verdict, counts, matrix cells with marked defects, findings and termbase."""
    try:
        return _page(job)
    except translate_qa.InvalidJob as exc:            # a demo file edited into an invalid one
        raise HTTPException(422, {"message": f"Not a valid translation job: {exc}", "expected": EXPECTED}) from None


@router.post("/upload")
def upload(file: UploadFile = File(...)) -> dict:
    """Check an uploaded translation job (YAML). An invalid file is a 422 with the reason - never a crash."""
    name = file.filename or "upload.yaml"
    raw = file.file.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, {"message": f"{name} is larger than 512 KB — not a translation job file."})
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, {"message": f"{name} is not a UTF-8 text file.", "expected": EXPECTED}) from None
    try:
        view = _view_of(text)
    except translate_qa.InvalidJob as exc:
        raise HTTPException(422, {"message": f"{name} is not a valid translation job: {exc}",
                                  "problems": str(exc).split("; "), "expected": EXPECTED}) from None
    except Exception as exc:  # noqa: BLE001 - an uploaded file must never crash the API
        msg = str(exc).splitlines()[0][:300] if str(exc) else type(exc).__name__
        raise HTTPException(422, {"message": f"{name} could not be checked: {msg}", "expected": EXPECTED}) from None
    key = f"upload-{view['sha'][:12]}"
    with _LOCK:
        _UPLOADS[key] = {"name": name, "text": text}
        _UPLOADS.move_to_end(key)
        while len(_UPLOADS) > 12:
            _UPLOADS.popitem(last=False)
    return _page(key)


@router.get("/termbase")
def termbase() -> dict:
    """Approved term per language and known non-approved variants (TB-MTC-001)."""
    md = masterdata.load()
    langs = list(LANG_ORDER)
    for t in md.termbase.values():
        langs += [lg for lg in t.get("approved", {}) if lg not in langs]
    meta = md.termbase_meta
    return {"meta": {"id": meta.get("termbase_id"), "version": meta.get("version"),
                     "effective_from": str(meta.get("effective_from") or "")},
            "langs": [_lang(lg) for lg in langs],
            "terms": [{"id": tid, "concept": t.get("concept"),
                       "approved": {lg: t["approved"][lg] for lg in langs if lg in t.get("approved", {})},
                       "forbidden": {lg: list(v) for lg, v in t.get("forbidden", {}).items()}}
                      for tid, t in md.termbase.items()],
            "note": "Synthetic demo termbase — linguist approval required in production."}


class ExplainBody(BaseModel):
    job: str = "returned"
    provider: str | None = None


@router.post("/explain")
def explain(body: ExplainBody) -> dict:
    """Plain-language explanation of every finding for the linguist (LLM from the request, else rules). Advisory:
    the findings and their severities never change. Returns the background job (poll /api/jobs/{id})."""
    label, text, _ = _source(body.job)
    view = _view_of(text)
    if not view["findings"]:
        raise HTTPException(409, {"refused": True, "message": "Nothing to explain — this job has no findings."})
    prov = core.resolve_provider(body.provider)
    before = [(f["id"], f["check"], f["severity"]) for f in view["findings"]]

    def work() -> dict:
        res = translate_qa.run_job(yaml.safe_load(text), explain=True, provider=prov)
        out = {"job_key": body.job, "provider_requested": prov,
               "explanations": {x["id"]: x.get("explanation") or "" for x in res["findings"]},
               "provenance": core.provenance(res.get("llm")),
               "findings_unchanged": [(x["id"], x["check"], x["severity"]) for x in res["findings"]] == before,
               "count": len(res["findings"]), "at": C.utc_now()}
        _EXPLAINED[view["sha"]] = out
        return out

    n = len(view["findings"])
    return jobs.start_call("translation-explain",
                           f"Explain {n} finding{'s' if n != 1 else ''} for the linguist ({label}) · {_model_name(prov)}",
                           work, mutating=False)


def _model_name(provider: str) -> str:
    """The model a language job runs on, for its title (as Prompt-to-Label and Reg-Watch name it): the selected
    Gemini model (cloud), Gemma 4 (local) or the rules engine."""
    if provider == "gemini":
        return f"{llm.gemini_display_name(llm.selected_gemini_model())} (cloud)"
    return {"ollama": "Gemma 4 (local)", "rules": "rules engine"}.get(provider, provider)


# ----------------------------------------------------------------------------- routes: change C3
def _label_png(vid: str, ver: str | None, w: int | None = None) -> str | None:
    return core.file_url(C.label_dir(vid) / f"{ver}.png", w) if ver else None


def _nfkc(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(text))).strip()


def _c3_patterns() -> dict[str, re.Pattern]:
    """Language of a printed warning line: the corrected job's text per language, placeholders as wildcards."""
    try:
        ph = C.load_yaml(DEMO_DIR / DEMO["corrected"]["file"])["phrases"]["PH-WARN-RBP"]
    except (OSError, KeyError, TypeError):
        return {}
    texts = {"en": ph["source"], **(ph.get("target") or {})}
    return {lg: re.compile(re.sub(r"\\\{\w+\\\}", r"\\S+", re.escape(_nfkc(t)))) for lg, t in texts.items()}


def _item_lang(item: dict, pats: dict[str, re.Pattern]) -> str | None:
    if item.get("kind") != "text":
        return None
    after = _nfkc(item.get("after") or "")
    return next((lg for lg, rx in pats.items() if rx.fullmatch(after)), None)


def _version_status(vid: str, ver: str | None, chg: dict) -> str | None:
    """Release status of a label version: "released", or "C1, awaiting release" when an unreleased change made it.
    Versions no change made (v1, the baseline) are released."""
    if not ver:
        return None
    for cid, rec in sorted(chg.items()):
        vs = ((rec.get("result") or {}).get("versions") or {}).get(vid) or []
        if len(vs) > 1 and vs[1] == ver:
            return "released" if str(rec.get("status", "")).startswith("approved") else f"{cid}, awaiting release"
    return "released"


def _redline_view(rec: dict, red: dict, pats: dict[str, re.Pattern], chg: dict | None = None) -> dict:
    vid = red["variant_id"]
    prev, new = (rec["result"].get("versions", {}).get(vid) or [None, None])[:2]
    sku, mk, pk = C.split_variant(vid)
    png = C.OUT / "changes" / "C3" / "redline" / f"{vid}.png"
    return {"variant_id": vid, "sku": sku, "market": mk, "pack": pk, "versions": [prev, new],
            "before_status": _version_status(vid, prev, chg if chg is not None else state.changes()),
            "changes": red.get("changes"), "kinds": red.get("kinds", []),
            "items": [{"kind": i.get("kind"), "before": i.get("before"), "after": i.get("after"),
                       "lang": _item_lang(i, pats)} for i in red.get("items", [])][:12],
            "redline_url": core.file_url(png), "redline_preview": core.file_url(png, 1400),
            "before_url": _label_png(vid, prev, 1400), "after_url": _label_png(vid, new, 1400),
            "before_full": _label_png(vid, prev), "after_full": _label_png(vid, new),
            "thumb": _label_png(vid, new, 480)}


def _impact_view(imp: dict | None) -> dict | None:
    if not imp:
        return None
    st = imp.get("stock") or {}
    return {"variant_count": imp.get("variant_count"), "by_market": imp.get("by_market", {}),
            "by_pack_level": imp.get("by_pack_level", {}), "languages": imp.get("languages", []),
            "element_count": imp.get("element_count"), "graph_query": imp.get("graph_query"),
            "stock": {"labels_on_hand": st.get("labels_on_hand"), "value_usd": st.get("value_usd"),
                      "status": st.get("status"), "disposition": st.get("disposition")},
            "actions": [{"id": a.get("id"), "title": a.get("title"), "required": a.get("required"),
                         "detail": a.get("detail"), "owner": a.get("owner")} for a in imp.get("actions", [])]}


def _c3() -> dict:
    sig = core.state_sig()
    co = state.change_orders().get("CO-0003", {})
    rec = state.changes().get("C3")
    status = "open" if not rec else "released" if str(rec.get("status", "")).startswith("approved") else "implemented"
    gate = _page("corrected")
    imp = rec.get("impact") if rec else None
    if imp is None:
        try:
            from labeltwin import changes, impact
            imp = impact.assess(changes.change_request_for("C3"), G=core.kg(sig))
        except Exception:  # noqa: BLE001 - the gate card still renders without the impact preview
            imp = None
    result = None
    if rec:
        r = rec.get("result", {})
        reds = r.get("redlines", [])
        feat = next((x for x in reds if x.get("variant_id") == FEATURED), reds[0] if reds else None)
        rev = r.get("released_versions_reverified") or {}
        pats = _c3_patterns()
        chg = state.changes()
        result = {"compiled": r.get("compiled"), "verdicts": r.get("verdicts", {}),
                  "min_layout_scale": r.get("min_layout_scale"), "min_font_pt": r.get("min_font_pt"),
                  "released_reverified": rev.get("verdicts"), "timing_s": rec.get("timing_s", {}),
                  "translation_qa": rec.get("translation_qa"), "status_text": rec.get("status"),
                  "featured": _redline_view(rec, feat, pats, chg) if feat else None,
                  "redlines": [_redline_view(rec, x, pats, chg) for x in reds]}
    records = [r for r in core.ledger_records(sig) if (r.get("payload") or {}).get("change_id") == "C3"]
    sigs = []
    for r in records:
        sg = (r.get("actor") or {}).get("signature")
        if r.get("event") == "approved" and sg:
            p = r.get("payload") or {}
            sigs.append({"seq": r.get("seq"), "ts": sg.get("signed_at") or r.get("ts"), "signed_by": sg.get("signed_by"),
                         "role": sg.get("role"), "meaning": sg.get("meaning"), "hash": r.get("hash"),
                         "object": p.get("object") or f"{len(p.get('variants', []))} label versions",
                         "kind": "linguist" if sg.get("role") == "Linguist" else "release"})
    released = next((r for r in records if r.get("event") == "released"), None)
    return {"change_id": "C3", "status": status, "status_text": (rec or {}).get("status"),
            "change_order": {"id": "CO-0003", "title": co.get("title"), "status": co.get("status"),
                             "origin": co.get("origin"), "approved_on": str(co.get("approved_on") or ""),
                             "approvals": co.get("approvals", []), "scope": co.get("scope", {}),
                             "disposition": co.get("disposition_of_existing_stock")},
            "gate": {"job_key": "corrected", "job": gate["job"], "verdict": gate["verdict"], "errors": gate["errors"],
                     "warnings": gate["warnings"], "pairs": gate["pairs_checked"],
                     "languages": [x["code"] for x in gate["languages"]]},
            "impact": _impact_view(imp), "result": result, "signatures": sigs,
            "released_at": released.get("ts") if released else None,
            "records": [core.record_view(r) for r in records[-40:]]}


@router.get("/c3")
def c3() -> dict:
    """Change C3 (CO-0003): the QA gate, the knowledge-graph impact, the result with label URLs, e-signatures."""
    return _c3()


@router.post("/c3/implement")
def c3_implement() -> dict:
    """Implement C3 from the linguist-corrected job: linguist e-signatures (simulated), recompile, blind verify,
    redline the 15 box labels (about 16 s on an idle laptop). Returns the background job; 409 if C3 already ran or a job
    is running."""
    rec = state.changes().get("C3")
    if rec:
        done = str(rec.get("status", "")).startswith("approved")
        raise HTTPException(409, {"refused": True, "message": "C3 is already " + (
            "approved and released" if done else "implemented") + " in this demo state — reset the demo to run it again."})
    gate = _page("corrected")
    if gate["errors"]:
        raise HTTPException(409, {"refused": True, "message": f"Translation QA of the corrected job is {gate['verdict']} "
                                                              f"({gate['errors']} errors) — fix them first."})
    return jobs.start_cli("implement-change", "C3", label="Implement C3 · RBP warning in 6 languages", timeout=900)


@router.post("/c3/approve")
def c3_approve() -> dict:
    """RA + QA e-signatures (simulated) on the new label versions of C3, then release."""
    from labeltwin.changes import ChangeRefused, approve_change
    try:
        jobs.run_now(lambda: approve_change("C3"))
    except ChangeRefused as exc:
        raise HTTPException(409, {"refused": True, "message": str(exc)}) from None
    return _c3()
