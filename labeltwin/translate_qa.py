"""Translate agent - Translation QA of a returned translation job (rules authoritative).

Checks per phrase x language: missing / empty translation, untranslated (copied) source text,
placeholder mismatch (``{rbp}`` renamed, dropped or hard-coded), termbase compliance (approved term
present, non-approved variants absent), locale number format (decimal comma for de/fr/it/es,
decimal point for en/ja), script check (Japanese), terminal punctuation and whitespace, and overflow
risk measured with the REAL fonts and template geometry at the minimum type size of the slot where
the phrase is printed. An LLM may add a plain-language explanation per finding for the linguist; it
never changes a finding or its severity.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from . import config as C
from . import layout, llm, masterdata
from .typeset import Ctx

PH_RX = re.compile(r"\{(\w+)\}")
NUM_RX = re.compile(r"(?<![\w{.,])(\d+)([.,])(\d+)(?![\w}])")
COMMA_LANGS = {"de", "fr", "it", "es"}
SLOTS = {   # where a phrase is printed -> (pack, market, block, style key in block cfg, max lines)
    "lang_row": ("BOX", "EU", "lang_block", "style", 2),
    "symbol_caption": ("BOX", "US", "symbols", "caption_style", None),
}


def _cjk(text: str) -> bool:
    return any(0x3040 <= ord(c) <= 0x9FFF for c in text)


def _is_warning_sentence(src: str) -> bool:
    """An imperative warning sentence ('Do not ... .'), not a symbol title."""
    s = src.strip()
    return bool(re.match(r"^(Do not|Never|Avoid)\b", s)) and s.endswith(".")


def _term_in(term: str, text: str) -> bool:
    if _cjk(term):
        return term in text
    return re.search(r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)", text.casefold()) is not None


def _slot_geometry(slot: str, lang: str) -> tuple[Ctx, str, float, int]:
    """(minimum-size typography context, style, available width in pt, max lines) for a slot."""
    pack, market, block, style_key, max_lines = SLOTS[slot]
    if slot == "symbol_caption" and lang == "ja":
        market = "JP"
    tid, tpl = layout.load_template(pack, market)
    cfg = tpl["blocks"].get(block, {})
    ctx = Ctx(tpl, 0.0)                                   # s = 0: minimum sizes (worst case)
    avail = (tpl["size_mm"][0] - 2 * tpl["margin_mm"]) * C.MM
    col_w = avail
    for band in tpl["bands"]:
        for col in band.get("cols", [{"w": "fill", "blocks": band.get("blocks", [])}]):
            if block in col["blocks"] and isinstance(col.get("w"), (int, float)):
                col_w = col["w"] * avail
    style = cfg.get(style_key, "lang" if slot == "lang_row" else "caption")
    if slot == "lang_row":
        width = col_w - ctx.tw("EN", cfg.get("tag_style", "tag")) - 1.3 * C.MM
    else:
        n, gap = cfg.get("per_row", 5), cfg.get("gap_mm", 2.0) * C.MM
        width = (col_w - gap * (n - 1)) / n
        max_lines = cfg.get("max_caption_lines", 3)
    return ctx, style, width, max_lines


def _lines_needed(text: str, slot: str, lang: str) -> tuple[int | None, int]:
    ctx, style, width, max_lines = _slot_geometry(slot, lang)
    sample = PH_RX.sub("00.0", text)                    # placeholders measured with a typical value
    ws = ctx.wrap(sample, style, width)
    return (None if ws is None else len(ws)), max_lines


def check_phrase(pid: str, entry: dict, lang: str, target: str | None, md, job: str) -> list[dict]:
    """All findings for one phrase in one target language."""
    src = entry["source"]
    out = []

    def f(check, sev, msg, suggestion=None):
        out.append({"job": job, "phrase_id": pid, "lang": lang, "check": check, "severity": sev, "message": msg,
                    "source": src, "target": target, "suggestion": suggestion})

    if target is None or not str(target).strip():
        f("missing", "error", "translation missing or empty", "translate and route to linguist approval")
        return out
    t = str(target)
    untranslated = lang != "en" and (t.strip().casefold() == src.strip().casefold() or _shared_run(src, t) >= 4)
    if untranslated:
        f("untranslated", "error", "target text is (largely) the English source", "translate the phrase")
    ps, pt = PH_RX.findall(src), PH_RX.findall(t)
    if sorted(ps) != sorted(pt):
        miss, extra = sorted(set(ps) - set(pt)), sorted(set(pt) - set(ps))
        parts = ([f"missing {', '.join('{' + x + '}' for x in miss)}"] if miss else []) + \
                ([f"unexpected {', '.join('{' + x + '}' for x in extra)}"] if extra else [])
        f("placeholder", "error", "placeholders differ from the source: " + "; ".join(parts or ["count differs"]),
          "keep every {placeholder} exactly as in the source; never hard-code values")
    if lang == "ja" and _is_warning_sentence(src) and not untranslated and _cjk(t):
        if "ください" in t or not t.rstrip().endswith("こと。"):
            f("style", "error", "Japanese label warnings use the regulatory imperative 「〜しないこと。」, "
                                "not the polite 「ください」 form (register must match the other label warnings)",
              "rephrase as 「…しないこと。」")
    for tid, term in ({} if untranslated else md.termbase).items():
        bad = [b for b in term.get("forbidden", {}).get(lang, []) if _term_in(b, t)]
        if bad:
            f("termbase", "error", f"non-approved term '{bad[0]}' ({term['concept']}, {tid}); approved: "
                                   f"'{term['approved'].get(lang)}'", f"replace with '{term['approved'].get(lang)}'")
        elif lang in term.get("approved", {}) and _term_in(term["approved"].get("en", "\x00"), src) \
                and not _term_in(term["approved"][lang], t):
            f("termbase", "error", f"approved term '{term['approved'][lang]}' ({term['concept']}, {tid}) not used",
              f"use '{term['approved'][lang]}'")
    for m in NUM_RX.finditer(t):
        if lang in COMMA_LANGS and m.group(2) == ".":
            f("number_format", "error", f"'{m.group(0)}' uses a decimal point; {lang} requires a decimal comma",
              f"{m.group(1)},{m.group(3)}")
        elif lang in ("en", "ja") and m.group(2) == "," and len(m.group(3)) != 3:
            f("number_format", "error", f"'{m.group(0)}' uses a decimal comma; {lang} requires a decimal point",
              f"{m.group(1)}.{m.group(3)}")
    if lang == "ja" and not _cjk(t):
        f("script", "error", "Japanese target contains no Japanese characters")
    end_src, end_t = src.rstrip()[-1:], t.rstrip()[-1:]
    if end_src == "." and end_t not in (".", "。"):
        f("punctuation", "warning", "source ends with a full stop, target does not")
    if t != t.strip() or "  " in t:
        f("whitespace", "warning", "leading/trailing or double spaces")
    slot = entry.get("slot")
    if slot in SLOTS:
        need, max_lines = _lines_needed(t, slot, lang)
        src_need, _ = _lines_needed(src, slot, "en")
        if need is None:
            f("overflow", "error", f"a word is wider than the {slot.replace('_', ' ')} at minimum type size")
        elif max_lines and need > max_lines:
            f("overflow", "error", f"needs {need} lines at minimum type size in the {slot.replace('_', ' ')} "
                                   f"(template allows {max_lines})", "shorten the translation or change the template")
        elif src_need and need > src_need:
            f("overflow", "warning", f"needs {need} lines vs {src_need} for the source at minimum type size — "
                                     "layout will shrink or reflow", "review the proof")
    return out


NEUTRAL = {"mm", "cm", "in", "atm", "ml", "kg", "rx"}


def _words(text: str) -> list[str]:
    """Language-bearing words only: no placeholders, numbers, units or abbreviations (RBP, NP)."""
    out = []
    for w in re.findall(r"[^\W\d_][\w'-]*", PH_RX.sub(" ", text)):
        if len(w) >= 3 and not w.isupper() and w.casefold() not in NEUTRAL:
            out.append(w.casefold())
    return out


def _shared_run(a: str, b: str) -> int:
    """Longest run of identical consecutive language-bearing words (case-insensitive)."""
    wa, wb = _words(a), _words(b)
    best = 0
    for i in range(len(wa)):
        for j in range(len(wb)):
            k = 0
            while i + k < len(wa) and j + k < len(wb) and wa[i + k] == wb[j + k]:
                k += 1
            best = max(best, k)
    return best


class InvalidJob(ValueError):
    """The translation job does not have the structure of data/demo_translations/*.yaml."""


def job_errors(job) -> list[str]:
    """Structural problems of a translation-job document (empty list = usable)."""
    if not isinstance(job, dict):
        return [f"the file must be a mapping (job, target_langs, phrases), not {type(job).__name__}"]
    errs = []
    if not isinstance(job.get("job"), (str, int)):
        errs.append("'job' (job id) is missing")
    tl = job.get("target_langs")
    if not isinstance(tl, list) or not all(isinstance(x, str) for x in tl):
        errs.append("'target_langs' must be a list of language codes")
    ph = job.get("phrases")
    if not isinstance(ph, dict) or not ph:
        errs.append("'phrases' must be a non-empty mapping of phrase id -> {source, target}")
    else:
        for pid, e in ph.items():
            if not isinstance(e, dict) or not isinstance(e.get("source"), str):
                errs.append(f"phrase {pid}: needs a 'source' text")
            elif not isinstance(e.get("target", {}), dict):
                errs.append(f"phrase {pid}: 'target' must map language -> text")
            elif e.get("langs") is not None and not isinstance(e.get("langs"), list):
                errs.append(f"phrase {pid}: 'langs' must be a list")
    return errs[:6]


def run_job(job: dict, md=None, explain: bool = False, provider: str | None = None) -> dict:
    """Translation QA of a translation-job dict (see data/demo_translations/)."""
    errs = job_errors(job)
    if errs:
        raise InvalidJob("; ".join(errs))
    t0 = time.perf_counter()
    md = md or masterdata.load()
    findings = []
    for pid, entry in job["phrases"].items():
        targets = entry.get("target", {})
        langs = entry.get("langs") or (job["target_langs"] if entry.get("complete", True) else list(targets))
        for lang in langs:
            findings += check_phrase(pid, entry, lang, targets.get(lang), md, job["job"])
    for i, fd in enumerate(findings, 1):
        fd["id"] = f"F{i}"
    expl = _explain(findings, provider) if explain and findings else None
    if expl and expl.data:
        by = {e["id"]: e["explanation"] for e in expl.data["explanations"]}
        for fd in findings:
            fd["explanation"] = by.get(fd["id"])
    errors = sum(1 for x in findings if x["severity"] == "error")
    by_check: dict[str, int] = {}
    for x in findings:
        by_check[x["check"]] = by_check.get(x["check"], 0) + 1
    langs_bad = sorted({x["lang"] for x in findings if x["severity"] == "error"})
    return {"job": job["job"], "change_order": job.get("change_order"), "vendor": job.get("vendor"),
            "phrases": len(job["phrases"]), "pairs_checked": sum(len(e.get("langs") or (job["target_langs"]
                                                                  if e.get("complete", True) else e.get("target", {})))
                                                                 for e in job["phrases"].values()),
            "findings": findings, "errors": errors, "warnings": len(findings) - errors, "by_check": by_check,
            "languages_with_errors": langs_bad,
            "verdict": "BLOCKED - fix errors before linguist approval" if errors else
                       "PASS WITH WARNINGS" if findings else "PASS",
            "llm": expl.provenance() if expl else None, "machine_ms": round((time.perf_counter() - t0) * 1000, 1)}


def run_file(path: str | Path, explain: bool = False, provider: str | None = None) -> dict:
    job = C.load_yaml(path)
    res = run_job(job, explain=explain, provider=provider)
    res["file"] = str(Path(path).relative_to(C.ROOT)).replace("\\", "/") if Path(path).is_absolute() else str(path)
    return res


EXPLAIN_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["explanations"],
                  "properties": {"explanations": {"type": "array", "items": {
                      "type": "object", "additionalProperties": False, "required": ["id", "explanation"],
                      "properties": {"id": {"type": "string"},
                                     "explanation": {"type": "string", "minLength": 10, "maxLength": 320}}}}}}
_TEMPLATES = {
    "missing": "No translation was delivered; the label cannot be compiled in this language until a linguist-approved text exists.",
    "untranslated": "The target still contains the English source text, so the label would show English in this language block.",
    "placeholder": "Placeholders are filled from master data at compile time; a renamed or hard-coded value breaks traceability and may print a wrong value.",
    "termbase": "Regulatory terms must use the approved termbase wording so all labels and the IFU say the same thing.",
    "number_format": "This language uses a different decimal separator; a wrong separator can make a value misreadable.",
    "script": "The Japanese block must be written in Japanese.",
    "punctuation": "Terminal punctuation differs from the source; check the sentence is complete.",
    "whitespace": "Stray spaces change line breaks and text matching; remove them.",
    "overflow": "Measured with the real font at the minimum allowed size, the text does not fit the space the template gives it.",
    "style": "Label warnings in Japanese use the regulatory imperative form so that all warnings on the label read consistently.",
}


def _explain(findings: list[dict], provider: str | None):
    ids = [f["id"] for f in findings]
    prompt = ("Explain each translation-QA finding in one plain sentence for a medical-device labeling linguist. "
              "Do not change severities or invent new findings.\n" +
              "\n".join(f"{f['id']} [{f['lang']}] {f['phrase_id']} {f['check']}: {f['message']}" for f in findings))

    def rules_fn():
        return {"explanations": [{"id": f["id"], "explanation": _TEMPLATES.get(f["check"], f["message"])[:320]}
                                 for f in findings]}

    def check_fn(data):
        got = [e["id"] for e in data["explanations"]]
        return [] if sorted(got) == sorted(ids) else [f"explanations for {sorted(set(ids) - set(got))} missing"]

    return llm.run_json("translation_qa_explanations", "You assist a regulatory labeling team. Answer in JSON.",
                        prompt, EXPLAIN_SCHEMA, rules_fn, check_fn, provider=provider)
