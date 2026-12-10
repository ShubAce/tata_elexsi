"""Audit trail: the hash-chained ledger as blocks, a record inspector, the e-signatures, a fresh re-verification
and a tamper test on an in-memory COPY (the six attacks of ``screens/8_audit_trail.py``).

Nothing here writes engine state: the ledger file and its anchor file are only read. Every read is cached on
``core.state_sig()`` (the ledger's size + mtime change with every appended record).
"""
from __future__ import annotations

import copy
import functools
import re
import time
from collections import Counter
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from labeltwin import config as C
from labeltwin import ledger, llm

from .. import core

router = APIRouter(prefix="/api/audit-trail", tags=["audit-trail"])

BEFORE, AFTER, TOTAL = 2, 4, 7   # tamper stage: >= 2 blocks before the target, <= 4 after, 7 in all

# (id, label, what the attacker does, needs a target record)
ATTACKS: tuple[tuple[str, str, str, bool], ...] = (
    ("edit", "Edit the record", "Change one field and leave the stored hash as it was.", True),
    ("edit_rehash", "Edit and re-compute its hash", "Change the field, then recompute the record's own hash.", True),
    ("delete", "Delete the record", "Remove the record from the file.", True),
    ("forge_rechain", "Forge it and re-chain every later record",
     "Change the field, then recompute every later prev_hash and hash.", True),
    ("truncate", "Truncate: delete the newest records from the last release on",
     "Cut the file back to just before the last anchored record.", False),
    ("append_forged", "Append a forged QA approval at the end",
     "Add a QA release approval with a valid link and a valid hash.", False),
)
ATTACK_IDS = {a[0] for a in ATTACKS}


# ----------------------------------------------------------------------------- small helpers
def _views():
    from cockpit import views          # Streamlit-free renderers (summary, actor text)
    return views


def _safe(fn, rec: dict, default: str = "") -> str:
    try:
        return str(fn(rec))
    except Exception:  # noqa: BLE001 - a damaged or forged record must still render
        return default


def _actor(rec: dict) -> dict:
    a = rec.get("actor")
    return a if isinstance(a, dict) else {}


def _payload(rec: dict) -> dict:
    p = rec.get("payload")
    return p if isinstance(p, dict) else {}


def _signature(rec: dict) -> dict | None:
    s = _actor(rec).get("signature")
    return s if isinstance(s, dict) else None


def _actor_short(rec: dict) -> str:
    """'QA reviewer (simulated)' -> 'QA reviewer'; 'Verify agent (blind)' -> 'Verify agent'."""
    a = _actor(rec)
    who = (_signature(rec) or {}).get("signed_by") if a.get("type") == "human" else None
    who = str(who or a.get("id") or a.get("type") or "")
    if who == SYSTEM_ACTOR:                      # the system actor of release / reset records
        return "LabelTwin"
    return (re.sub(r"\s*\([^)]*\)", "", who).strip() or who).replace(" -> ", " → ")


SYSTEM_ACTOR = "labeltwin"                       # ledger.append's default actor id (stored as it is)
_AUTHOR = re.compile(r"Author agent \((gemini|ollama|rules)\)")
_GEMMA = re.compile(r"gemma(\d+(?:\.\d+)?)(?::(\d+(?:\.\d+)?[bm]))?(?::.*)?", re.I)


def local_model_name(model: Any) -> str:
    """The local model as the Studio names it: 'gemma4:12b' -> 'Gemma 4 12B'; any other Ollama model as it is."""
    m = _GEMMA.fullmatch(str(model or "").strip())
    if not m:
        return str(model or "") or "Gemma 4"
    return f"Gemma {m[1]}" + (f" {m[2].upper()}" if m[2] else "")


def model_name(provider: Any, prov: Any = None) -> str:
    """The model behind a language-task result, from its provenance: 'Gemini 3.5 Flash-Lite (cloud)',
    'Gemma 4 12B (local)', 'rules'."""
    p = prov if isinstance(prov, dict) else {}
    model = p.get("model") if p.get("provider") in (None, provider) else None
    if provider == "gemini":
        return f"{llm.gemini_display_name(str(model or '') or None)} (cloud)"
    if provider == "ollama":
        return f"{local_model_name(model)} (local)"
    return "rules"


def _n(v: Any) -> Any:
    return len(v) if isinstance(v, (list, dict, tuple)) else v


def _join(*parts: Any) -> str:
    return " · ".join(str(p) for p in parts if p not in (None, "", []))


# ----------------------------------------------------------------------------- display text of a record
# Display only: the stored records keep their text (they are hash-chained). The Studio lists (cockpit events, the
# Reg-Watch audit card, the audit trail) read the summary from here.
_CO_CHANGE = {"CO-0001": "C1", "CO-0002": "C2", "CO-0003": "C3"}
_TYPE_WORD = {"symbol_version_change": "symbol version change", "no_label_impact": "no label impact",
              "process_requirement": "process requirement", "rule_change": "rule change",
              "master_data_change": "master data change", "phrase_change": "phrase change"}
_PLURAL = re.compile(r"(\d[\d,]*)([^\d()]{0,40}?)\b([A-Za-z]+)\(s\)")
_WORD_S = re.compile(r"(?<=[A-Za-z])\(s\)")          # 'language(s)', never a clause letter as in 'Annex I 23.2(s)'
_PACK_ID = re.compile(r"(?<![\w-])ISO(?=\d{4,5}-\d)")  # pack id 'ISO15223-1:2021'; a check id 'EN-ISO15223-DATES' stays
_TYPES = re.compile(r"\b(" + "|".join(_TYPE_WORD) + r")\b")


def tidy(text: Any) -> str:
    """Engine wording as the Studio shows it: '45 label(s)' -> '45 labels', '1 label(s)' -> '1 label',
    'language(s)' -> 'languages', a spaced ' - ' -> ' — ', 'symbol_version_change' -> 'symbol version change', a
    symbol-pack id 'ISO15223-1:2021+A1:2025' -> 'ISO 15223-1:2021+A1:2025'."""
    s = _PLURAL.sub(lambda m: f"{m[1]}{m[2]}{m[3]}{'' if m[1] == '1' else 's'}", str(text or ""))
    s = _PACK_ID.sub("ISO ", _WORD_S.sub("s", s)).replace(" - ", " — ")
    return _TYPES.sub(lambda m: _TYPE_WORD[m[1]], s)


# Which clause a failed check id stands for, as the Label Inspector names it ('EU-MDR-ART20' -> 'MDR Art. 20(5)').
_IDENTITY_REF = "job ticket / LS-001 4.6"             # labeltwin/verify.py: the artwork-identity check
_RISK_CONTROL = re.compile(r"QMS-(RC-\d+)")           # rules.RuleEngine: risk-control pseudo clauses


def _rule_files() -> str:
    from labeltwin import rules
    return "|".join(core.file_sig(C.RULES / f) for f in sorted(rules.PACK_FILES.values()))


@functools.lru_cache(maxsize=2)
def _clause_refs(sig: str) -> dict[str, str]:  # noqa: ARG001 - cache key (the rule-pack files)
    """Check id -> clause reference over every rule pack under rules/ (the packs the verifier loads)."""
    from labeltwin import rules
    out = {"LABEL-IDENTITY": _IDENTITY_REF}
    for pid in rules.PACK_FILES:
        try:
            out.update({cl.id: cl.ref for cl in rules.load_pack(pid).clauses})
        except Exception:  # noqa: BLE001 - a missing or damaged pack: its check ids are shown as they are
            continue
    return out


def short_ref(ref: str) -> str:
    """A clause reference as the Inspector's clause chip shows it (web/components/inspector/format.ts shortRef):
    'GS1 General Specifications - human readable interpretation (HRI) rules' -> 'GS1 GenSpecs · HRI rules',
    'EN ISO 15223-1:2021 5.1.3 / 5.1.4 (harmonised standard)' -> 'EN ISO 15223-1:2021 5.1.3 / 5.1.4'."""
    s = re.sub(r"^GS1 General Specifications", "GS1 GenSpecs", str(ref))
    s = re.sub(r" [-—] human readable interpretation \(HRI\) rules$", " · HRI rules", s)
    s = re.sub(r" [-—] AI definitions and element string rules$", " · AI rules", s)
    s = re.sub(r" [-—] (symbol specification tables|check digit calculation).*$", "", s)
    s = re.sub(r"\s*\((harmonised standard|simplified|ISO 8601)\)$", "", s)
    return re.sub(r"\s*\([^)]*simplified\)$", "", s)


def clause_label(check_id: Any) -> str:
    """'EU-MDR-ART20' -> 'MDR Art. 20(5)', 'QMS-RC-003' -> 'ISO 14971 risk control RC-003'; an id without a known
    clause is shown as it is."""
    cid = str(check_id)
    m = _RISK_CONTROL.fullmatch(cid)
    try:
        ref = f"ISO 14971 risk control {m[1]}" if m else _clause_refs(_rule_files()).get(cid)
    except Exception:  # noqa: BLE001 - display text never fails a page
        ref = None
    return short_ref(ref) if ref else cid


_FILE_SOURCE = re.compile(r"(demo file|uploaded file) (.+)", re.S)


def artifact_text(art: Any) -> str:
    """What an Inspector run verified, without folders: 'demo file data/demo_uploads/EU_BOX_….pdf' ->
    'demo file EU_BOX_….pdf' (the stored record keeps the path)."""
    s = str(art or "")
    m = _FILE_SOURCE.fullmatch(s)
    if not m:
        return s
    name = re.split(r"[\\/]", m[2])[-1]
    return f"{m[1]} {name}"


def _verify_summary(p: dict) -> str:
    """'MTC-PB-3015_EU_BOX — demo file EU_BOX_MTC-PB-3015_defective_DEMO.pdf → FAIL (failed: MDR Art. 20(5),
    EN ISO 15223-1:2021 5.1.3 / 5.1.4, MDR Art. 10(11) +4 more)' - the failed checks by their clause."""
    vid, ver, art = p.get("variant_id"), p.get("version"), p.get("artifact")
    if not art:
        head = f"{vid} {ver}"
    else:
        head = f"{vid} — {artifact_text(art)}" if "upload" in str(ver) else f"{vid} {ver} — {artifact_text(art)}"
    fc = p.get("failed_checks") or []
    labels = list(dict.fromkeys(clause_label(c) for c in fc)) if isinstance(fc, list) else []
    more = len(labels) - 3
    failed = f" (failed: {', '.join(labels[:3])}" + (f" +{more} more" if more > 0 else "") + ")" if labels else ""
    return tidy(f"{head} → {p.get('verdict')}{failed}")


def _labels(n: Any) -> str:
    return _count(n, "label")


def _count(n: Any, word: str) -> str:
    """'15 labels', '1 label' (a plain plural for the display text)."""
    return f"{n} {word if n == 1 else word + 's'}"


def sec1(s: Any) -> str:
    """Seconds to one decimal, rounded as the Studio rounds them (JavaScript toFixed: half up on the exact value), so a
    duration reads the same in a ledger line and on a page: 34.35 -> '34.4', 37.25 -> '37.3'."""
    from decimal import ROUND_HALF_UP, Decimal
    return str(Decimal(float(s)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _read_by(prov: Any) -> str:
    """Which model read a notice: 'Gemini 3.5 Flash-Lite (cloud)', 'Gemma 4 12B (local)', 'deterministic rules'."""
    p = prov if isinstance(prov, dict) else {}
    used = p.get("provider")
    if used in ("gemini", "ollama"):
        return model_name(used, p)
    return "deterministic rules" + (" (fallback)" if p.get("fallback_reason") else "")


def _change_head(p: dict) -> str:
    """'CO-0001 / C1' - the change order and the change it belongs to (either alone when only one is known)."""
    co = p.get("change_order")
    cid = p.get("change_id") or _CO_CHANGE.get(str(co))
    return " / ".join(str(x) for x in (co, cid) if x)


def signs(rec: dict) -> str:
    """What an e-signature signs, without its meaning: 'CO-0001 / C1 · RW-001 rule delta',
    'CO-0001 / C1 · 15 labels v2', 'BASELINE-V1 · 45 labels v1', 'C3 · phrase PH-WARN-RBP v2 [de]'."""
    p = _payload(rec)
    obj = str(p.get("object") or "")
    if obj.startswith("regulatory delta"):
        return _join(_change_head(p), f"{obj[len('regulatory delta'):].strip()} rule delta")
    if obj:
        return _join(_change_head(p), obj)
    vs = p.get("variants")
    if isinstance(vs, list):
        vers = p.get("versions")
        ver = (", ".join(sorted({str(v) for v in vers.values()})) if isinstance(vers, dict) and vers
               else str(p.get("version") or ""))
        what = _labels(len(vs)) + (f" {ver}" if re.fullmatch(r"v\d+(, v\d+)*", ver) else f" · {ver}" if ver else "")
        return _join(_change_head(p), what)
    return _change_head(p) or "approval"


def summary(rec: dict) -> str:
    """One line per ledger record for the Studio's lists: the engine's summary (cockpit.views) with plain plurals and
    em dashes; e-signatures name their change order; a Reg-Watch read names its model; seconds to one decimal."""
    p, e = _payload(rec), rec.get("event")
    try:
        if e == "regwatch" and p.get("notice_id"):
            kind = _TYPE_WORD.get(str(p.get("change_type")), tidy(p.get("change_type")))
            return f"{p['notice_id']}: {kind} · read by {_read_by(p.get('llm'))}"
        if e == "approved":
            if str(p.get("object") or "").startswith("regulatory delta"):
                return f"{signs(rec)} approved"
            return _join(signs(rec), tidy((_signature(rec) or {}).get("meaning") or p.get("decision")))
        if e == "released" and isinstance(p.get("variants"), list):
            head = _change_head(p)
            return f"{_labels(len(p['variants']))} released" + (f" ({head})" if head else "")
        if e == "change_implemented":
            total = (p.get("timing_s") or {}).get("total")
            return f"{p.get('change_id')}: {_labels(p.get('variants'))}" + (f" in {sec1(total)} s" if total is not None else "")
        if e == "impact_assessed":
            mk = " · ".join(f"{k} {v}" for k, v in (p.get("by_market") or {}).items())
            return _join(f"{p.get('change_id')}: {p.get('variant_count')} affected {'label' if p.get('variant_count') == 1 else 'labels'}", mk)
        if e == "verify":
            return _verify_summary(p)
    except Exception:  # noqa: BLE001 - a damaged or forged record must still render
        pass
    return tidy(_safe(_views().event_summary, rec))


def _subject(rec: dict) -> str:
    """What a record is about, in a few words (the block's second line)."""
    p, e = _payload(rec), rec.get("event")
    if e in ("compile", "verify"):
        vid, ver, art = p.get("variant_id"), p.get("version"), p.get("artifact")
        if art and "upload" in str(ver):
            return _join(vid, artifact_text(art))
        return " ".join(str(x) for x in (vid, ver) if x) or str(e)
    if e == "approved":
        if p.get("object"):
            return str(p["object"])
        k = _n(p.get("variants"))
        return _join(_labels(k) if k else None, p.get("change_id")) or "approval"
    if e == "released":
        k = _n(p.get("variants"))
        return _join(_labels(k) if k else None, p.get("change_id")) or "release"
    if e == "rejected":
        return str(p.get("object") or "request")
    if e == "regwatch":
        kind = p.get("change_type")
        return _join(p.get("notice_id"), _TYPE_WORD.get(str(kind), tidy(kind)) if kind else None)
    if e == "change_proposed":
        return _join(p.get("change_id"), p.get("change_order"))
    if e == "impact_assessed":
        return _join(p.get("change_id"), _count(p.get("variant_count"), "variant") if p.get("variant_count") is not None else None)
    if e == "change_implemented":
        return _join(p.get("change_id"), _count(p.get("variants"), "variant") if p.get("variants") is not None else None)
    if e == "redline":
        return _join(p.get("change_id"), _count(p.get("variants"), "redline") if p.get("variants") is not None else None)
    if e == "phrase_drafted":
        return str(p.get("phrase_id") or "phrase")
    if e == "translation_qa":
        return str(p.get("job") or p.get("change_id") or "translation job")
    if e == "note":
        return str(p.get("object") or "note")
    if e == "demo_reset":
        return "baseline v1 rebuilt"
    if e == "llm_probe":
        return str(p.get("model") or "LLM probe")
    s = summary(rec)
    return s[:60] + ("…" if len(s) > 60 else "")


def _verdict(rec: dict) -> str | None:
    p, e = _payload(rec), rec.get("event")
    if e in ("verify", "translation_qa") and p.get("verdict"):
        return str(p["verdict"])
    if e == "rejected":
        return "REFUSED"
    return None


def _hash_ok(rec: dict) -> bool:
    try:
        return ledger.record_hash(rec) == rec.get("hash")
    except (TypeError, ValueError):
        return False


def _kind(issue: str) -> str:
    """Which mechanism reported a problem: hash · link · sequence · anchor · malformed."""
    s = issue.lower()
    if "malformed" in s:
        return "malformed"
    if "anchor" in s or "truncated" in s:
        return "anchor"
    if "sequence number" in s:
        return "sequence"
    if "prev_hash" in s:
        return "link"
    if "does not match its hash" in s:
        return "hash"
    return "other"


def _problems(res: dict) -> list[dict]:
    return [{"index": p.get("index"), "issue": p.get("issue"), "kind": _kind(str(p.get("issue", "")))}
            for p in res.get("problems") or []]


def _anchors() -> list[dict]:
    return ledger.read_anchors(ledger.anchor_path())


def _anchor_lookup(anchors: list[dict]) -> tuple[dict[int, str], set[tuple[int, str]]]:
    """Anchors by ledger position (as ``ledger._anchor_problems`` compares them) and as (seq, hash) pairs."""
    by_pos: dict[int, str] = {}
    pairs: set[tuple[int, str]] = set()
    for a in anchors:
        if a.get("damaged") or a.get("seq") is None:
            continue
        by_pos[a["seq"]] = a.get("hash")
        pairs.add((a["seq"], a.get("hash")))
    return by_pos, pairs


def actor_text(rec: dict) -> str:
    """Who acted, as the Studio shows it (display only - the stored actor ids stay as they are): the system actor
    'labeltwin' reads 'LabelTwin'; a drafting agent names its model as a Reg-Watch read does ('Author agent (gemini)'
    -> 'Author agent · Gemini 3.5 Flash-Lite (cloud)', '… · Gemma 4 12B (local)', '… · rules'); an older record's
    'Reg-Watch RW-001 -> LabelTwin' reads with an arrow, '→'."""
    a = _actor(rec)
    aid = str(a.get("id") or "")
    if a.get("type") != "human":
        if aid == SYSTEM_ACTOR:
            return "LabelTwin"
        m = _AUTHOR.fullmatch(aid)
        if m:
            try:
                return f"Author agent · {model_name(m[1], _payload(rec).get('llm'))}"
            except Exception:  # noqa: BLE001 - a damaged or forged record must still render
                pass
    return _safe(_views().actor_text, rec, aid).replace(" -> ", " → ")


def _compact(rec: dict, i: int) -> dict:
    """A ledger record shaped as one block of the chain (no payload)."""
    a = _actor(rec)
    return {"index": i, "seq": rec.get("seq"), "ts": rec.get("ts"), "event": rec.get("event"),
            "actor": actor_text(rec), "actor_short": _actor_short(rec),
            "actor_type": a.get("type"), "subject": _subject(rec), "summary": summary(rec),
            "verdict": _verdict(rec), "hash": rec.get("hash"), "prev_hash": rec.get("prev_hash"),
            "esign": a.get("type") == "human", "anchored_event": rec.get("event") in ledger.ANCHORED,
            "malformed": None}


def _blocks(items: list[tuple[int, dict | None, str | None]], anchors: list[dict]) -> list[dict]:
    """Every ledger line as a block with the same checks as :func:`ledger.verify_chain` (content hash, link to the
    previous record, sequence number, anchor) - per record, so the chain can be drawn link by link."""
    by_pos, pairs = _anchor_lookup(anchors)
    out: list[dict] = []
    prev: str | None = ledger.GENESIS
    for i, rec, err in items:
        if rec is None:
            out.append({"index": i, "seq": None, "ts": None, "event": None, "actor": "", "actor_short": "",
                        "actor_type": None, "subject": "unreadable line", "summary": err or ledger.MALFORMED,
                        "verdict": None, "hash": None, "prev_hash": None, "esign": False, "anchored_event": False,
                        "malformed": err or ledger.MALFORMED, "hash_ok": False, "link_ok": False, "seq_ok": False,
                        "anchor": None})
            prev = None
            continue
        b = _compact(rec, i)
        anchored_hash = by_pos.get(i)
        if i in by_pos and anchored_hash != rec.get("hash"):
            anchor = "mismatch"
        elif b["anchored_event"] and (rec.get("seq"), rec.get("hash")) not in pairs:
            anchor = "unanchored"
        elif i in by_pos:
            anchor = "ok"
        else:
            anchor = None
        b.update(hash_ok=_hash_ok(rec), link_ok=prev is not None and rec.get("prev_hash") == prev,
                 seq_ok=rec.get("seq") == i, anchor=anchor)
        prev = rec.get("hash")
        out.append(b)
    return out


# ----------------------------------------------------------------------------- cached reads
@functools.lru_cache(maxsize=4)
def _lines(sig: str) -> tuple:
    """Every non-empty ledger line as (index, record or None, error) - damaged lines included."""
    try:
        return tuple(ledger.scan())
    except OSError:
        return ()


@functools.lru_cache(maxsize=4)
def _chain_blocks(sig: str) -> tuple[dict, ...]:
    return tuple(_blocks(list(_lines(sig)), _anchors()))


def _integrity(ch: dict) -> dict:
    probs = _problems(ch)
    return {"ok": bool(ch.get("ok")), "count": ch.get("count", 0), "head": ch.get("head"),
            "first_bad_index": ch.get("first_bad_index"), "problem_count": len(probs), "problems": probs[:8],
            "anchors": {"count": (ch.get("anchors") or {}).get("count", 0),
                        "last_seq": (ch.get("anchors") or {}).get("last_seq")}}


def _artifacts(arts: dict) -> dict:
    return {"ok": bool(arts.get("ok")), "checked": arts.get("checked", 0),
            "problem_count": len(arts.get("problems") or []),
            "problems": [{"issue": p.get("issue"), "seq": p.get("seq"), "variant_id": p.get("variant_id")}
                         for p in (arts.get("problems") or [])[:6]],
            "skipped_print_proof_approvals": arts.get("skipped_print_proof_approvals", 0)}


def _esign_view(rec: dict, pairs: set[tuple[int, str]]) -> dict:
    s = _signature(rec) or {}
    p = _payload(rec)
    if isinstance(p.get("artifact_sha256"), dict):
        bound, kind = len(p["artifact_sha256"]), str(p.get("artifact_kind") or "label PDF")
    elif p.get("text_sha256"):
        bound, kind = 1, "approved text"
    elif p.get("approval_sha256"):
        bound, kind = 1, "approved rule delta"
    else:
        bound, kind = 0, None
    return {"seq": rec.get("seq"), "ts": rec.get("ts"), "event": rec.get("event"),
            "signed_by": s.get("signed_by") or _actor(rec).get("id"), "role": s.get("role") or _actor(rec).get("role"),
            "meaning": s.get("meaning") or p.get("decision"), "signed_at": s.get("signed_at") or rec.get("ts"),
            "method": s.get("method"), "what": summary(rec), "signs": signs(rec), "object": _subject(rec),
            "change_id": p.get("change_id"), "change_order": p.get("change_order"),
            "bound": bound, "bound_kind": kind, "hash": rec.get("hash"),
            "anchored": (rec.get("seq"), rec.get("hash")) in pairs, "hash_ok": _hash_ok(rec)}


# ----------------------------------------------------------------------------- endpoints
@router.get("/overview")
def overview() -> dict:
    """Integrity of the chain (+ anchors) and of the e-signed files, record counts, head and newest record."""
    sig = core.state_sig()
    recs = core.ledger_records(sig)
    ch = core.chain(sig)
    events = Counter(r.get("event") for r in recs)
    actors = Counter(_actor(r).get("type") or "unknown" for r in recs)
    last = recs[-1] if recs else None
    return {"sig": sig, "integrity": _integrity(ch), "artifacts": _artifacts(core.artifacts(sig)),
            "events": [{"event": e, "count": n} for e, n in events.most_common()],
            "actors": {"agent": actors.get("agent", 0), "human": actors.get("human", 0),
                       "system": actors.get("system", 0)},
            "esignatures": actors.get("human", 0), "genesis": ledger.GENESIS,
            "anchored_events": sorted(ledger.ANCHORED),
            "newest": ({"seq": last.get("seq"), "ts": last.get("ts"), "event": last.get("event")} if last else None),
            "oldest_ts": recs[0].get("ts") if recs else None, "synthetic_notice": C.SYNTHETIC_NOTICE}


@router.get("/records")
def records() -> dict:
    """Every ledger line in file order as a chain block with its per-record checks (no payloads)."""
    sig = core.state_sig()
    blocks = list(_chain_blocks(sig))
    return {"sig": sig, "count": len(blocks), "genesis": ledger.GENESIS,
            "head": blocks[-1]["hash"] if blocks else ledger.GENESIS, "records": blocks}


@router.get("/records/{seq}")
def record(seq: int) -> dict:
    """The stored record and its checks: content hash recomputed, link to the previous record (or genesis), link
    from the next record, anchor; plus the neighbours as blocks."""
    sig = core.state_sig()
    lines = list(_lines(sig))
    blocks = list(_chain_blocks(sig))
    pos = next((k for k, (_i, r, _e) in enumerate(lines) if r is not None and r.get("seq") == seq), None)
    if pos is None:
        raise HTTPException(404, f"no ledger record #{seq}")
    _i, rec, _e = lines[pos]
    prev_rec = lines[pos - 1][1] if pos > 0 else None
    next_rec = lines[pos + 1][1] if pos + 1 < len(lines) else None
    expected_prev = (prev_rec or {}).get("hash") if pos > 0 else ledger.GENESIS
    try:
        recomputed = ledger.record_hash(rec)
    except (TypeError, ValueError):
        recomputed = None
    by_pos, pairs = _anchor_lookup(_anchors())
    anchored_event = rec.get("event") in ledger.ANCHORED
    anchor_hash = by_pos.get(pos)
    return {
        "block": blocks[pos], "record": rec, "summary": summary(rec),
        "checks": {
            "content": {"ok": recomputed == rec.get("hash"), "stored": rec.get("hash"), "recomputed": recomputed},
            "prev": {"ok": rec.get("prev_hash") == expected_prev and (pos == 0 or prev_rec is not None),
                     "genesis": pos == 0, "stored": rec.get("prev_hash"), "expected": expected_prev,
                     "seq": (prev_rec or {}).get("seq") if pos > 0 else None},
            "next": ({"ok": next_rec.get("prev_hash") == rec.get("hash"), "seq": next_rec.get("seq"),
                      "prev_hash": next_rec.get("prev_hash")} if next_rec is not None
                     else {"ok": None, "seq": None, "prev_hash": None, "head": pos == len(lines) - 1}),
            "anchor": {"applies": anchored_event or anchor_hash is not None,
                       "ok": ((rec.get("seq"), rec.get("hash")) in pairs and anchor_hash in (None, rec.get("hash")))
                       if (anchored_event or anchor_hash is not None) else None,
                       "anchored_hash": anchor_hash, "events": sorted(ledger.ANCHORED)},
            "sequence": {"ok": rec.get("seq") == pos, "position": pos},
        },
        "esign": _signature(rec),
        "prev": blocks[pos - 1] if pos > 0 else None,
        "next": blocks[pos + 1] if pos + 1 < len(blocks) else None,
        "position": {"index": pos, "count": len(lines)},
    }


@router.get("/esignatures")
def esignatures() -> dict:
    """Every human e-signature in the ledger (newest first) with what it binds and whether it is anchored."""
    sig = core.state_sig()
    _by_pos, pairs = _anchor_lookup(_anchors())
    rows = [_esign_view(r, pairs) for r in reversed(core.ledger_records(sig)) if _actor(r).get("type") == "human"]
    roles = Counter(str(r["role"] or "unknown") for r in rows)
    return {"count": len(rows), "by_role": [{"role": k, "count": v} for k, v in roles.most_common()],
            "anchored": sum(1 for r in rows if r["anchored"]), "signatures": rows,
            "note": "Simulated e-signatures — no identity check, no re-authentication; not Part 11 compliant. Each record "
                    "carries the manifest fields (signer, role, meaning, time) bound to the artefact hashes. "
                    "Not a validated system."}


def _candidates(recs: list[dict]) -> list[dict]:
    """Records worth tampering with - the same selection as screens/8 (newest of each kind, then the head)."""
    if not recs:
        return []
    body = recs[:-1]                     # not the head record: its successor shows the broken link
    release_sigs = [r for r in reversed(body) if r.get("event") == "approved" and _payload(r).get("variants")]
    failed = [r for r in reversed(body) if r.get("event") == "verify" and _payload(r).get("verdict") == "FAIL"]
    other_sigs = [r for r in reversed(body) if r.get("event") == "approved" and not _payload(r).get("variants")]
    released = [r for r in reversed(body) if r.get("event") == "released"]
    picked = [("release e-signature", release_sigs[:1]), ("failed verification", failed[:1]),
              ("other e-signature", other_sigs[:1]), ("release record", released[:1]), ("newest record", recs[-1:])]
    out, seen = [], set()
    for kind, rs in picked:
        for r in rs:
            if r.get("seq") in seen:
                continue
            seen.add(r.get("seq"))
            out.append({"seq": r.get("seq"), "event": r.get("event"), "kind": kind, "actor": _actor_short(r),
                        "subject": _subject(r), "summary": summary(r),
                        "anchored_event": r.get("event") in ledger.ANCHORED})
    return out


@router.get("/tamper/options")
def tamper_options() -> dict:
    """The six attacks and the candidate records (as on the Streamlit page); default = forge the release
    e-signature."""
    recs = list(core.ledger_records(core.state_sig()))
    cands = _candidates(recs)
    return {"attacks": [{"id": i, "label": lb, "does": d, "needs_target": t} for i, lb, d, t in ATTACKS],
            "targets": cands, "count": len(recs),
            "default": {"seq": cands[0]["seq"] if cands else None, "attack": "edit"}}


class TamperIn(BaseModel):
    seq: int | None = None
    attack: str = "edit"


def _edit(r: dict) -> tuple[str, dict]:
    """Apply the attacker's edit to record ``r`` in place (as screens/8 does); returns (change text, field diff)."""
    p = r.get("payload")
    if not isinstance(p, dict):
        p = r["payload"] = {}
    sig = _signature(r)
    if r.get("event") == "verify" and not (p.get("verdict") == "PASS" and not p.get("failed_checks")):
        old = p.get("verdict")
        p["verdict"], p["failed_checks"] = "PASS", []
        return (f"payload.verdict: {old} → PASS (hide a failed verification)",
                {"field": "payload.verdict", "old": str(old), "new": "PASS"})
    if r.get("event") == "approved" and sig is not None and sig.get("signed_by") != "QA manager (forged)":
        old = sig.get("signed_by")
        sig["signed_by"] = "QA manager (forged)"
        return (f"signature.signed_by: {old} → QA manager (forged)",
                {"field": "actor.signature.signed_by", "old": str(old), "new": "QA manager (forged)"})
    old = p.get("note")
    p["note"] = "released without approval"
    return ("payload.note added: 'released without approval'",
            {"field": "payload.note", "old": None if old is None else str(old), "new": "released without approval"})


@router.post("/tamper")
def tamper(body: TamperIn) -> dict:
    """Tamper with an in-memory COPY of the ledger and verify the copy (hash chain + anchor file). The ledger file
    is never written; it is re-verified afterwards to prove it."""
    if body.attack not in ATTACK_IDS:
        raise HTTPException(422, f"unknown attack '{body.attack}' — one of {sorted(ATTACK_IDS)}")
    recs = list(core.ledger_records(core.state_sig()))
    if not recs:
        raise HTTPException(409, {"refused": True, "message": "The ledger is empty — reset the demo baseline first."})
    needs_target = next(a[3] for a in ATTACKS if a[0] == body.attack)
    t0 = time.perf_counter()
    cp = copy.deepcopy(recs)
    keys = [f"r{k}" for k in range(len(cp))]          # stable block identity across the attack
    changed: dict[str, str] = {}
    old_hash: dict[str, str] = {}
    edit: dict | None = None
    target = None
    i = None
    if needs_target:
        if body.seq is None:
            raise HTTPException(422, "this attack needs a target record (seq)")
        i = next((k for k, r in enumerate(cp) if r.get("seq") == body.seq), None)
        if i is None:
            raise HTTPException(404, f"no ledger record #{body.seq}")
        target = _compact(recs[i], i)

    if body.attack == "delete":
        change = f"record #{body.seq} ({cp[i].get('event')}) deleted"
        del cp[i]
        del keys[i]
    elif body.attack == "truncate":
        last = max((k for k, x in enumerate(cp) if x.get("event") in ledger.ANCHORED), default=len(cp) - 1)
        k = len(cp) - last
        change = f"the newest {k} {'record' if k == 1 else 'records'} deleted (#{cp[last].get('seq')} to #{cp[-1].get('seq')})"
        target = _compact(recs[last], last)
        i = last
        cp, keys = cp[:last], keys[:last]
    elif body.attack == "append_forged":
        forged = {"seq": cp[-1]["seq"] + 1, "ts": cp[-1]["ts"], "event": "approved",
                  "actor": ledger.e_signature("QA manager (forged)", "Quality Assurance", "Approved for release"),
                  "payload": {"object": "forged release approval", "decision": "approved"},
                  "prev_hash": cp[-1]["hash"]}
        forged["hash"] = ledger.record_hash(forged)
        cp.append(forged)
        keys.append("forged")
        changed["forged"] = "appended"
        change = f"forged QA approval appended as record #{forged['seq']} with a valid link and hash"
    else:
        r = cp[i]
        change, edit = _edit(r)
        changed[keys[i]] = "edited"
        if body.attack == "edit_rehash":
            old_hash[keys[i]] = r.get("hash")
            r["hash"] = ledger.record_hash(r)
            changed[keys[i]] = "rehashed"
            change += "; the record's own hash is recomputed to hide the edit"
        elif body.attack == "forge_rechain":
            for k in range(i, len(cp)):
                old_hash[keys[k]] = cp[k].get("hash")
                if k > i:
                    cp[k]["prev_hash"] = cp[k - 1]["hash"]
                    changed[keys[k]] = "rechained"
                cp[k]["hash"] = ledger.record_hash(cp[k])
            changed[keys[i]] = "rehashed"
            change += f"; then every hash from #{body.seq} to #{cp[-1].get('seq')} is re-computed (re-chained)"

    anchors_file = ledger.anchor_path()
    res = ledger.verify_chain(records=cp, anchors=anchors_file)
    chain_only = ledger.verify_chain(records=cp, anchors=False)
    t1 = time.perf_counter()
    orig = ledger.verify_chain()                          # the real file, re-verified: still intact?
    t2 = time.perf_counter()

    anchors = ledger.read_anchors(anchors_file)
    before_all = _blocks([(k, r, None) for k, r in enumerate(recs)], anchors)
    after_all = _blocks([(k, r, None) for k, r in enumerate(cp)], anchors)
    probs = _problems(res)
    by_pos: dict[int, list[dict]] = {}
    for p in probs:
        by_pos.setdefault(p["index"], []).append(p)
    for k, b in enumerate(after_all):
        key = keys[k]
        try:
            recomputed = ledger.record_hash(cp[k])
        except (TypeError, ValueError):
            recomputed = None
        b.update(key=key, changed=changed.get(key), old_hash=old_hash.get(key), issues=by_pos.get(k, []),
                 recomputed=recomputed)
    for k, b in enumerate(before_all):
        b.update(key=f"r{k}", changed=None, old_hash=None, issues=[], recomputed=b["hash"])

    n, m = len(recs), len(cp)
    if body.attack == "append_forged":
        lo, hi_b, hi_a = max(0, n - (TOTAL - 1)), n, m
    else:
        after = min(AFTER, n - 1 - i)                      # fill the stage: more context before a late target
        lo = max(0, i - max(BEFORE, TOTAL - 1 - after))
        hi_b = min(n, i + after + 1)
        hi_a = m if body.attack == "truncate" else min(m, hi_b - (1 if body.attack == "delete" else 0))
    first_bad = res.get("first_bad_index")
    return {
        "attack": next({"id": a[0], "label": a[1], "does": a[2]} for a in ATTACKS if a[0] == body.attack),
        "target": target, "change": change, "edit": edit,
        "detected": not res["ok"], "first_bad_index": first_bad,
        "problems": probs, "problem_count": len(probs),
        "mechanisms": sorted({p["kind"] for p in probs}),
        "chain_only": {"ok": chain_only["ok"], "first_bad_index": chain_only.get("first_bad_index"),
                       "problem_count": len(chain_only.get("problems") or [])},
        "anchors": {"count": len(anchors), "caught": chain_only["ok"] and not res["ok"]},
        "copy": {"count": m, "head": res.get("head")},
        "ledger_file": {"ok": orig["ok"], "count": orig["count"], "head": orig.get("head"),
                        "first_bad_index": orig.get("first_bad_index"),
                        "anchors": (orig.get("anchors") or {}).get("count", 0)},
        "window": {"before": before_all[lo:hi_b], "after": after_all[lo:hi_a], "start": lo,
                   "hidden_before": lo, "hidden_after_before": n - hi_b, "hidden_after_after": m - hi_a,
                   "flagged_after_window": sum(1 for p in probs if p["index"] is not None and hi_a <= p["index"] < m)},
        "dangling_anchors": [p for p in probs if p["index"] is not None and p["index"] >= m],
        "elapsed_ms": {"copy_and_verify": round((t1 - t0) * 1000, 1), "ledger_file": round((t2 - t1) * 1000, 1)},
        "ran_at": C.utc_now(),
    }


@router.post("/verify")
def verify_now() -> dict:
    """Re-verify the ledger file (every hash and link + the anchor file) and every e-signed label file now,
    bypassing the cache. Read-only."""
    from labeltwin import integrity
    t0 = time.perf_counter()
    ch = ledger.verify_chain()
    t1 = time.perf_counter()
    try:
        arts = integrity.verify_artifacts()
    except Exception as exc:  # noqa: BLE001 - report, never crash the page
        arts = {"ok": False, "checked": 0, "problems": [{"issue": f"integrity check failed: {exc}"}]}
    t2 = time.perf_counter()
    return {"integrity": _integrity(ch), "artifacts": _artifacts(arts), "checked_at": C.utc_now(),
            "elapsed_ms": {"chain": round((t1 - t0) * 1000, 1), "artifacts": round((t2 - t1) * 1000, 1)}}
