"""Author agent - GenAI drafting of a NEW safety phrase, gated by RA and linguist approval.

Flow (every step is written to the hash-chained ledger):
1. ``draft(request)``: the LLM (local Ollama, or Gemini if ``GEMINI_API_KEY`` is set, else a rules
   template) drafts the English warning + DE/FR/IT/ES/JA translations as JSON; the draft must pass the
   JSON schema and deterministic rules (imperative "Do not ..." style, length, grounding in the
   request, no duplicate of an existing phrase, Translation QA of every language). It enters the phrase
   library as PENDING: English "pending RA approval", translations "pending linguist approval".
2. ``approve_source``: simulated RA e-signature on the English source.
3. ``approve_translation``: simulated linguist e-signature per language (only after the source is
   approved and only if Translation QA passes).
   Every approval stores the sha256 of the approved text (state + ledger): a text edited after its approval
   is no longer approved (:mod:`masterdata` refuses to compile it, the verifier does not accept it).
4. ``preview(pid, variant)``: compiles a box label with the new warning - refused while any needed
   language is not approved ("only approved phrases can be compiled").
"""
from __future__ import annotations

import hashlib
import re
import time

from . import config as C
from . import compiler, ledger, llm, masterdata, state, translate_qa, verify
from .layout import LayoutError
from .rules import RuleEngine

LANGS = ("de", "fr", "it", "es", "ja")
OUT_DIR = C.OUT / "authoring"
DRAFT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["title", "hazard", "en", "translations", "rationale"],
    "properties": {
        "title": {"type": "string", "minLength": 5, "maxLength": 120},
        "hazard": {"type": "string", "minLength": 5, "maxLength": 240},
        "en": {"type": "string", "minLength": 8, "maxLength": 90},
        "translations": {"type": "object", "additionalProperties": False, "required": list(LANGS),
                         "properties": {lg: {"type": "string", "minLength": 2, "maxLength": 140} for lg in LANGS}},
        "rationale": {"type": "string", "maxLength": 400}}}
# Rules-template glossary (deterministic fallback; demo translations - linguist approval required)
GLOSSARY = {
    "power injectors": {"en": "Do not use with power injectors.",
                        "de": "Nicht mit Hochdruckinjektoren verwenden.",
                        "fr": "Ne pas utiliser avec un injecteur automatique.",
                        "it": "Non utilizzare con iniettori automatici.",
                        "es": "No utilizar con inyectores automáticos.",
                        "ja": "パワーインジェクターと併用しないこと。"},
}


def _object(request: str) -> str | None:
    m = re.search(r"(?:not to use|do not use|never use|against using)\s+(?:it\s+|the (?:device|catheter)\s+)?"
                  r"(?:with|together with)\s+(?:a\s+|an\s+)?([a-z][a-z \-]{2,40}?)\s*(?:[.;,]|$)", request.lower())
    return m.group(1).strip() if m else None


STOP = {"a", "an", "the", "to", "of", "on", "in", "with", "for", "about", "not", "do", "use", "using", "add", "new",
        "warning", "warn", "label", "labels", "please", "that", "it", "and", "or", "device", "catheter", "never",
        "against", "together", "statement", "phrase", "users", "user"}


def _slug(request: str) -> str:
    """Whole words of the request object (or its key words) - never cut in half, at most 3 words / 24 chars."""
    obj = _object(request)
    words = re.findall(r"[a-zA-Z]+", obj or request)
    words = [w.upper() for w in words if w.lower() not in STOP and len(w) > 1]
    out = []
    for w in words:
        if len("-".join(out + [w])) > 24 or len(out) == 3:
            break
        out.append(w)
    return "-".join(out)


def phrase_id_for(request: str, taken: set[str] | frozenset = frozenset()) -> str:
    """Phrase id ``PH-WARN-<WHOLE-WORDS>``; unique against ``taken`` (library phrases and existing drafts):
    a draft never reuses the id of an approved library phrase or of another draft."""
    slug = _slug(request) or "DRAFT-" + hashlib.sha256(request.strip().lower().encode("utf-8")).hexdigest()[:6].upper()
    base = f"PH-WARN-{slug}"
    if base not in taken:
        return base
    n = 2
    while f"{base}-{n}" in taken:
        n += 1
    return f"{base}-{n}"


# Proper nouns a drafted title may name mid-sentence: they keep their capital in sentence case.
PROPER_NOUNS = frozenset({"English", "German", "French", "Italian", "Spanish", "Japanese", "Europe", "European",
                          "Union", "Japan"})
_WORD = re.compile(r"^([^A-Za-z]*)([A-Za-z][A-Za-z']*)(.*)$", re.S)


def _sentence_word(part: str) -> str:
    """Lower a Title-Case word ('Injector' -> 'injector'); acronyms and all-caps tokens (RBP, MRI, IFU, EU, US),
    mixed-case words (eIFU), proper nouns and single letters other than 'A' stay as they are."""
    m = _WORD.match(part)
    if not m:
        return part
    lead, word, rest = m.groups()
    if word in PROPER_NOUNS:
        return part
    title_cased = word == "A" or (len(word) > 1 and word[0].isupper() and word[1:].islower())
    return lead + word.lower() + rest if title_cased else part


def sentence_case(title: str) -> str:
    """A drafted phrase title in the Studio's sentence case: 'Power Injector Prohibition Warning' -> 'Power injector
    prohibition warning'. The first letter is upper case; another word is lowered only when it is in Title Case, so
    acronyms (RBP, MRI, IFU, EU, US), tokens with digits (5.1.2, 0.014, 12B), mixed-case words and the names of
    languages keep their form. Hyphenated words are handled part by part ('Single-Use' -> 'single-use')."""
    words = []
    for tok in str(title or "").split(" "):
        words.append(tok if any(ch.isdigit() for ch in tok) else
                     "".join(_sentence_word(p) for p in re.split(r"(-)", tok)))
    out = " ".join(words)
    first = re.search(r"[A-Za-z][A-Za-z']*", out)
    if first and first.group(0).islower():      # 'power injector warning' -> 'Power injector warning'
        i = first.start()
        out = out[:i] + out[i].upper() + out[i + 1:]
    return out


def rules_draft(request: str) -> dict:
    obj = _object(request) or "the requested item"
    g = GLOSSARY.get(obj) or GLOSSARY.get(obj.rstrip("s") + "s")
    en = g["en"] if g else f"Do not use with {obj}."
    tr = {lg: (g[lg] if g else f"[{lg}] translation required") for lg in LANGS}
    return {"title": f"Warning — do not use with {obj}", "hazard": f"use with {obj} outside the device's rating",
            "en": en, "translations": tr, "rationale": "rules template (deterministic fallback)"}


def draft_checks(d: dict, request: str, md) -> list[str]:
    """Deterministic acceptance rules for a drafted phrase (any provider)."""
    errs = []
    en = d["en"].strip()
    if not re.match(r"^(Do not|Never|Use only|Avoid)\b", en):
        errs.append("warning must be an imperative 'Do not ...' sentence (ISO 15223-1 / IEC 82079-1 style)")
    if not en.endswith("."):
        errs.append("warning must end with a full stop")
    obj = _object(request)
    if obj and not any(w in en.lower() for w in obj.split() if len(w) > 3):
        errs.append(f"English text does not mention '{obj}' from the request (ungrounded)")
    for pid, ph in md.phrases.items():
        if ph.get("text", {}).get("en", "").strip().lower() == en.lower():
            errs.append(f"duplicates existing phrase {pid}")
    job = {"job": "authoring-draft", "target_langs": list(LANGS),
           "phrases": {"DRAFT": {"source": en, "slot": "lang_row", "target": d["translations"]}}}
    for f in translate_qa.run_job(job, md=md)["findings"]:
        if f["severity"] == "error":
            errs.append(f"[{f['lang']}] {f['check']}: {f['message']}")
    return errs


def _drafts() -> dict:
    return state.read_yaml("phrase_drafts.yaml", {"phrases": {}})


def _save(d: dict) -> None:
    state.write_yaml("phrase_drafts.yaml", d)


def _termbase_brief(md) -> str:
    """The approved termbase as prompt lines (grounding: the same terms the translation checks enforce)."""
    lines = []
    for tid, term in sorted(md.termbase.items()):
        ap = term.get("approved", {})
        bad = [f"{lg}: {', '.join(v)}" for lg, v in sorted(term.get("forbidden", {}).items()) if v]
        lines.append(f"- {tid} {term.get('concept')}: " + "; ".join(f"{lg} '{ap[lg]}'" for lg in ("en",) + LANGS if lg in ap)
                     + (f" (forbidden - {' | '.join(bad)})" if bad else ""))
    return "\n".join(lines)


def draft(request: str, provider: str | None = None) -> dict:
    """LLM drafts a new warning phrase; it is stored as PENDING with its provenance."""
    t0 = time.perf_counter()
    md = masterdata.load()
    prompt = (f"Request from the risk-management team: '{request}'.\nDraft ONE short warning for the label of a "
              "sterile single-use PTCA balloon catheter, in the imperative style of ISO 15223-1 symbol titles "
              "('Do not ...', max 90 characters, ending with a full stop), plus German, French, Italian, Spanish and "
              "Japanese translations using standard medical-device terminology. The Japanese warning must use the "
              "regulatory imperative ending 「〜しないこと。」 (never the polite 「ください」), like the existing label "
              "warning 「定格破裂圧（RBP）を超えて加圧しないこと。」. Give a short title, the hazard and a one-sentence rationale.\n"
              "Approved termbase (use the approved term wherever its concept appears; never a forbidden variant):\n"
              + _termbase_brief(md))
    call = llm.run_json("phrase_drafting", "You are a medical-device labeling writer. Answer with JSON only.",
                        prompt, DRAFT_SCHEMA, lambda: rules_draft(request), lambda d: draft_checks(d, request, md),
                        provider=provider)
    d = call.data
    st = _drafts()
    pid = phrase_id_for(request, taken=set(md.phrases) | set(st["phrases"]))
    rec = {"title": sentence_case(d["title"]), "version": 1, "hazard": d["hazard"], "request": request,
           "text": {"en": d["en"], **d["translations"]},
           "status": {"en": "pending RA approval", **{lg: "pending linguist approval" for lg in LANGS}},
           "category": "warning", "origin": f"GenAI draft ({call.provider}, {call.model})", "rationale": d["rationale"],
           "draft_rule_errors": call.rule_errors, "llm": call.provenance()}
    st["phrases"][pid] = rec
    _save(st)
    ledger.append("phrase_drafted", {"phrase_id": pid, "request": request, "text": rec["text"],
                                     "status": rec["status"], "llm": call.provenance()},
                  actor={"type": "agent", "id": f"Author agent ({call.provider})"})
    return {"phrase_id": pid, **rec, "machine_s": round(time.perf_counter() - t0, 2)}


def _draft(st: dict, pid: str) -> dict:
    if pid not in st["phrases"]:
        raise KeyError(f"{pid} is not a drafted phrase (library phrases change only through an approved change order)")
    return st["phrases"][pid]


def approve_source(pid: str, user: str = "RA reviewer (simulated)") -> dict:
    st = _drafts()
    ph = _draft(st, pid)
    ph["status"]["en"] = "approved"
    ph.setdefault("approved_sha256", {})["en"] = C.sha256_text(ph["text"]["en"])      # approval bound to the text
    _save(st)
    ledger.append("approved", {"object": f"phrase {pid} [en] source", "decision": "approved", "text": ph["text"]["en"],
                               "text_sha256": ph["approved_sha256"]["en"], "note": "demo: simulated RA e-signature"},
                  actor=ledger.e_signature(user, "Regulatory Affairs", "Approved - source text"))
    return ph


def approve_translation(pid: str, lang: str, user: str | None = None) -> dict:
    st = _drafts()
    ph = _draft(st, pid)
    if ph["status"].get("en") != "approved":
        raise PermissionError(f"{pid}: the English source must be RA-approved before translations")
    job = {"job": "approval", "target_langs": [lang],
           "phrases": {pid: {"source": ph["text"]["en"], "slot": "lang_row", "target": {lang: ph["text"].get(lang)}}}}
    qa = translate_qa.run_job(job)
    if qa["errors"]:
        raise PermissionError(f"{pid} [{lang}]: Translation QA errors — " +
                              "; ".join(f["message"] for f in qa["findings"] if f["severity"] == "error"))
    if ph.get("approved_sha256", {}).get("en") != C.sha256_text(ph["text"]["en"]):
        raise PermissionError(f"{pid}: the English source changed after RA approval — re-approve the source first")
    ph["status"][lang] = "approved"
    ph.setdefault("approved_sha256", {})[lang] = C.sha256_text(ph["text"][lang])
    _save(st)
    user = user or f"Linguist {lang.upper()} (simulated)"
    ledger.append("approved", {"object": f"phrase {pid} [{lang}] translation", "decision": "approved",
                               "text": ph["text"][lang], "text_sha256": ph["approved_sha256"][lang],
                               "translation_qa": qa["verdict"], "note": "demo: simulated linguist e-signature"},
                  actor=ledger.e_signature(user, "Linguist", "Approved - translation"))
    return ph


def preview(pid: str, vid: str = "MTC-PB-3015_US_BOX") -> dict:
    """Compile a BOX label with the new warning; refused while a needed language is not approved."""
    md = masterdata.load()
    v = state.latest_version(vid) or "v1"
    try:
        spec = compiler.build_spec(vid, f"{v}-preview", md=md, engine=RuleEngine(md), extra_warnings=[pid])
        pdf, png, lay = compiler.render_spec(spec)
    except (compiler.CompileError, LayoutError) as exc:
        kind = "layout" if isinstance(exc, LayoutError) else "approval"
        reason = (f"does not fit the template at the minimum type size ({exc}) — text never overflows: change the "
                  "template / die line or move the warning to the IFU" if kind == "layout" else str(exc))
        ledger.append("rejected", {"object": f"preview compile {vid} with {pid}", "reason": reason},
                      actor={"type": "agent", "id": "Design agent (compiler)"})
        return {"compiled": False, "variant_id": vid, "blocked_by": kind, "reason": reason}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    base = OUT_DIR / f"{pid}_{vid}_preview"
    base.with_suffix(".pdf").write_bytes(pdf)
    base.with_suffix(".png").write_bytes(png)
    rep = verify.verify_bytes(pdf, png, variant_hint=vid, batch_hint=md.skus[vid.split("_")[0]].lot, md=md,
                              annotate_to=str(base) + "_verify.png")
    ledger.append("compile", {"variant_id": vid, "version": f"{v}-preview", "reason": f"preview of authored phrase {pid}",
                              "pdf_sha256": hashlib.sha256(pdf).hexdigest(), "verdict": rep["verdict"],
                              "layout_scale": lay.scale, "min_font_pt": round(lay.min_font_pt, 2)},
                  actor={"type": "agent", "id": "Design agent (compiler)"})
    return {"compiled": True, "variant_id": vid, "png": str(base.with_suffix(".png")), "verdict": rep["verdict"],
            "layout_scale": lay.scale, "min_font_pt": round(lay.min_font_pt, 2),
            "failed": [r["id"] for r in rep["checks"] if r["status"] == "fail"]}
