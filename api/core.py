"""Shared, state-aware read access for the LabelTwin API (no Streamlit runtime needed).

Mirrors :mod:`cockpit.data`: every expensive loader takes the *state signature* (size + mtime of the
hash-chained ledger and the runtime state files). Every engine action appends to the ledger, so the
caches refresh by themselves after a recompile, an approval or a demo reset. Paths are never sent to
the browser: :func:`file_url` turns an engine file into a ``/files/...`` URL served by :mod:`api.files`.
"""
from __future__ import annotations

import contextlib
import csv
import functools
import re
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any, Iterator

from labeltwin import config as C
from labeltwin import graph, ledger, llm, masterdata, regwatch

PROVIDER_LABELS = {"ollama": "gemma4:12b (local)", "rules": "Rules only (no LLM)", "gemini": "Gemini (cloud)"}

AGENTS = (  # (name, what it does, actor-id prefix in the ledger) - same as cockpit.data.AGENTS
    ("Reg-Watch", "regulatory notice → validated rule delta", "Reg-Watch agent"),
    ("Impact", "graph traversal → affected labels and actions", "Impact agent"),
    ("Author (GenAI)", "prompt → change request; drafts new phrases", "Author agent"),
    ("Design", "constraint layout → PDF + PNG + Label-BOM", "Design agent"),
    ("Translate", "Translation QA (termbase, placeholders, fit)", "Translate agent"),
    ("Verify", "blind verification of the artwork + redline", "Verify agent"),
)

# One engine writer at a time (in-process actions and child-process jobs). Reads never take it.
ENGINE_LOCK = threading.RLock()


# ----------------------------------------------------------------------------- background warm-up vs engine jobs
# The API warms its caches in the background (api.main): for seconds it reads label files, Label-BOMs and the ledger
# under out/. A demo reset deletes those folders, and on Windows a file another process holds open cannot be deleted
# (the reset would fail). So the warm-up runs in short gated steps: none starts while an engine job is starting or
# running, and a reset waits for the step in flight before its child process starts.
_WARM_CV = threading.Condition()
_WARM_GATE = {"steps": 0, "holds": 0}


class WarmupStopped(RuntimeError):
    """A background warm-up step was refused: an engine job is starting or running."""


def engine_job_running() -> bool:
    """Is a job that writes engine state running (demo reset, change implementation, approval)?"""
    from . import jobs      # api.jobs imports this module
    try:
        return jobs.active_job()["job"] is not None
    except Exception:  # noqa: BLE001 - a status check never raises
        return False


@contextlib.contextmanager
def warm_step() -> Iterator[None]:
    """One step of the background cache warm-up; raises :class:`WarmupStopped` instead of starting while an engine job
    is starting (:func:`hold_warmup`) or running."""
    with _WARM_CV:
        if _WARM_GATE["holds"] or engine_job_running():
            raise WarmupStopped("an engine job is starting or running")
        _WARM_GATE["steps"] += 1
    try:
        yield
    finally:
        with _WARM_CV:
            _WARM_GATE["steps"] -= 1
            _WARM_CV.notify_all()


@contextlib.contextmanager
def hold_warmup(wait_s: float = 15.0) -> Iterator[None]:
    """Around the start of an engine job: no new warm-up step starts, and the steps in flight are waited for (at most
    ``wait_s``) before the block runs. Once the job is registered, :func:`warm_step` sees it running."""
    with _WARM_CV:
        _WARM_GATE["holds"] += 1
        _WARM_CV.wait_for(lambda: _WARM_GATE["steps"] == 0, timeout=wait_s)
    try:
        yield
    finally:
        with _WARM_CV:
            _WARM_GATE["holds"] -= 1


# ----------------------------------------------------------------------------- signatures
def _stat(p: Path) -> str:
    try:
        s = p.stat()
        return f"{p.name}:{s.st_size}:{s.st_mtime_ns}"
    except OSError:
        return f"{p.name}:-"


def state_sig() -> str:
    """Signature of the demo state (ledger + its anchor file + runtime state files). The anchor file is part of it
    because an approval/release record is written a moment before its anchor: a chain check cached between the two
    writes would otherwise keep reporting "no anchor" (ledger broken) until the next ledger record."""
    anchors = C.LEDGER_PATH.parent / "anchors" / f"{C.LEDGER_PATH.stem}_anchors.jsonl"
    files = [C.LEDGER_PATH, anchors] + (sorted(C.STATE_DIR.glob("*")) if C.STATE_DIR.exists() else [])
    return "|".join(_stat(p) for p in files)


def file_sig(path: Path | str) -> str:
    return _stat(Path(path))


# ----------------------------------------------------------------------------- files -> URLs
def file_url(path: str | Path | None, w: int | None = None) -> str | None:
    """Browser URL of an engine file: ``/files/out/<path under OUT>`` or ``/files/proj/<path under the project>``.
    ``w`` asks for a down-scaled PNG (galleries). Returns None for a missing file or a path outside both roots."""
    if not path:
        return None
    p = Path(path)
    if not p.is_absolute():
        p = C.ROOT / p
    try:
        p = p.resolve()
    except OSError:
        return None
    if not p.exists():
        return None
    q = f"?w={int(w)}" if w else ""
    v = f"{'&' if q else '?'}v={int(p.stat().st_mtime)}"       # cache-buster: a recompiled file gets a new URL
    for prefix, root in (("out", C.OUT.resolve()), ("proj", C.ROOT.resolve())):
        try:
            return f"/files/{prefix}/{p.relative_to(root).as_posix()}{q}{v}"
        except ValueError:
            continue
    return None


def rel(path: str | Path) -> str:
    """Project-relative path for display (like cockpit.data.rel)."""
    try:
        return str(Path(path).resolve().relative_to(C.ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


# ----------------------------------------------------------------------------- portfolio
@functools.lru_cache(maxsize=8)
def portfolio(sig: str) -> tuple[dict, ...]:
    """One row per label variant: latest version, artifacts (as URLs), Label-BOM facts and verification result."""
    md = masterdata.load()
    rows = []
    for vid in md.variants():
        sku, mk, pk = C.split_variant(vid)
        rec = md.skus[sku]
        row: dict[str, Any] = {"variant_id": vid, "sku": sku, "market": mk, "pack": pk, "ref": rec.ref,
                               "size": f"{rec.diameter_mm} x {rec.length_mm} mm", "latest": None, "verdict": None}
        d = C.label_dir(vid)
        if (d / "label_bom.json").exists():
            boms = C.read_json(d / "label_bom.json")
            ver = boms["latest"]
            b = boms["versions"][ver]
            row.update(latest=ver, versions=sorted(boms["versions"], key=lambda v: int(v[1:])),
                       symbol_pack=b["symbol_pack"], template=b["template"], part_no=b["label_part_no"],
                       elements=len(b["elements"]), printed=b["trace_coverage"]["printed_elements"],
                       traced=b["trace_coverage"]["traced_to_source_and_requirement"],
                       spec_sha=b["spec_sha256"], pdf_sha=b["artifacts"]["pdf_sha256"],
                       layout_scale=b["layout"]["scale"], min_font=b["layout"]["min_font_pt"],
                       rule_packs=b["rule_packs"],
                       png_url=file_url(d / f"{ver}.png"), png_thumb=file_url(d / f"{ver}.png", 480),
                       pdf_url=file_url(d / f"{ver}.pdf"))
            vp = d / f"{ver}_verify.json"
            if vp.exists():
                rep = C.read_json(vp)
                row.update(verdict=rep["verdict"], risk=rep["risk_score"], counts=rep["counts"],
                           verdict_note=rep.get("verdict_note"), mdr=rep.get("mdr_23_2"),
                           evaluated_on=rep.get("evaluated_on"), verify_png_url=file_url(d / f"{ver}_verify.png"))
        rows.append(row)
    return tuple(rows)


@functools.lru_cache(maxsize=16)
def bom(vid: str, sig: str) -> dict | None:
    p = C.label_dir(vid) / "label_bom.json"
    return C.read_json(p) if p.exists() else None


# ----------------------------------------------------------------------------- ledger
@functools.lru_cache(maxsize=8)
def ledger_records(sig: str) -> tuple[dict, ...]:
    """Well-formed ledger records (a damaged line is reported by :func:`chain`, never raised here)."""
    try:
        return tuple(ledger.read())
    except OSError:
        return ()


@functools.lru_cache(maxsize=8)
def chain(sig: str) -> dict:
    """Chain check incl. the anchor file; an unreadable file reads as BROKEN at record 0 instead of an error."""
    try:
        return ledger.verify_chain()
    except Exception as exc:  # noqa: BLE001 - the integrity status must always be reportable
        return {"ok": False, "count": 0, "head": "unreadable", "first_bad_index": 0,
                "problems": [{"index": 0, "issue": f"ledger unreadable: {exc}"}], "anchors": {"count": 0}}


@functools.lru_cache(maxsize=4)
def artifacts(sig: str) -> dict:
    """Every e-signed label version on disk is the signed file (sha256 in the approval record)."""
    from labeltwin import integrity
    try:
        return integrity.verify_artifacts()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "checked": 0, "problems": [{"issue": f"integrity check failed: {exc}"}]}


@functools.lru_cache(maxsize=8)
def agent_activity(sig: str) -> tuple[dict, ...]:
    """Ledger events per agent (count, event kinds, last timestamp)."""
    recs = ledger_records(sig)
    out = []
    for name, role, prefix in AGENTS:
        mine = [r for r in recs if r.get("actor", {}).get("type") == "agent"
                and str(r["actor"].get("id", "")).startswith(prefix)]
        out.append({"agent": name, "role": role, "events": len(mine),
                    "kinds": dict(Counter(r["event"] for r in mine)), "last": mine[-1]["ts"] if mine else None})
    return tuple(out)


# ----------------------------------------------------------------------------- knowledge graph
_KG: dict[str, Any] = {}
_KG_LOCK = threading.Lock()


def kg(sig: str):
    """Label Knowledge Graph (master data, active rule packs, Label-BOMs, ledger); rebuilt when the state changes."""
    with _KG_LOCK:
        if sig not in _KG:
            _KG.clear()
            _KG[sig] = graph.build()
        return _KG[sig]


# ----------------------------------------------------------------------------- evaluation
def eval_paths() -> tuple[Path, Path]:
    return C.OUT / "eval" / "summary.json", C.OUT / "eval" / "per_class.csv"


@functools.lru_cache(maxsize=4)
def _read_json_cached(path: str, sig: str):
    return C.read_json(path)


def eval_summary() -> dict | None:
    p, _ = eval_paths()
    return _read_json_cached(str(p), file_sig(p)) if p.exists() else None


@functools.lru_cache(maxsize=4)
def _per_class(path: str, sig: str) -> tuple[dict, ...]:
    with open(path, newline="", encoding="utf-8") as fh:
        return tuple(dict(r) for r in csv.DictReader(fh))


def per_class_rows() -> list[dict] | None:
    """Per-class evaluation rows as dicts of strings (cast where you use them)."""
    _, p = eval_paths()
    return list(_per_class(str(p), file_sig(p))) if p.exists() else None


# ----------------------------------------------------------------------------- notices, LLM
def notices() -> list[dict]:
    return regwatch.list_notices()


_OLLAMA: dict[str, Any] = {"t": 0.0, "v": None}


def ollama_status() -> dict:
    """Is the local Ollama server answering (1.5 s timeout)? Cached for 20 s."""
    now = time.time()
    if _OLLAMA["v"] is None or now - _OLLAMA["t"] > 20:
        tags = llm.ollama_tags(timeout=1.5)
        _OLLAMA.update(t=now, v={"up": tags is not None, "models": tags or [], "model": llm.OLLAMA_MODEL})
    return _OLLAMA["v"]


def providers() -> list[dict]:
    """Selectable language-model providers: Gemini (cloud) only when a key is configured (GEMINI_API_KEY in the
    environment or in .env / web/.env), then the local model and the rules engine. Gemini's label names the model
    selected in the Studio (see :func:`llm.gemini_status`), the local model's as the Studio names it ('Gemma 4 12B
    (local)'; PROVIDER_LABELS keeps the model id, which other routes use as data)."""
    out = []
    if llm.gemini_configured():
        out.append({"id": "gemini", "label": f"{llm.gemini_display_name(llm.selected_gemini_model())} (cloud)"})
    out += [{"id": "ollama", "label": f"{local_model_name(llm.OLLAMA_MODEL)} (local)"},
            {"id": "rules", "label": PROVIDER_LABELS["rules"]}]
    return out


def resolve_provider(requested: str | None) -> str:
    """The provider to use for a language task: the browser's choice if valid, else the llm-probe default."""
    ids = {p["id"] for p in providers()}
    if requested in ids:
        return requested  # type: ignore[return-value]
    dp = llm.default_provider()
    return dp if dp in ids else "rules"


def short_reason(fb: str, limit: int = 60) -> str:
    """A fallback reason for a pill: without the "Gemini <kind>: " prefix and Google's detail after " — ", cut at the
    first colon when still long ("rule checks rejected the LLM output: ..." -> "rule checks rejected the LLM output")."""
    text = re.sub(r"^Gemini [a-z_]+: ", "", str(fb or "").strip())
    text = text.split(" — ")[0].strip()
    if len(text) > limit and ":" in text:
        text = text.split(":")[0].strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def attempted_label(prov: dict) -> str:
    """The model that was asked and did not answer: "Gemini 3.6 Flash (cloud)", "Gemma 4 12B (local)" (the local model
    as the Studio names it; the stored model id stays 'gemma4:12b'). Records made before the attempted model was
    recorded name the provider only (the local one by the model it runs, as PROVIDER_LABELS did)."""
    req, model = prov.get("requested"), prov.get("attempted_model")
    if req == "gemini" and model:
        return f"{llm.gemini_display_name(model)} (cloud)"
    if req == "ollama":
        return f"{local_model_name(model or llm.OLLAMA_MODEL)} (local)"
    return PROVIDER_LABELS.get(req, req or "LLM")


def local_model_name(model: str) -> str:
    """'gemma4:12b' -> 'Gemma 4 12B': the local model as the Studio names it, from the same helper that names it in the
    ledger's actors (:func:`api.routes.audit.local_model_name`, which imports this module, hence the late import). The
    model id as it is should that module not load: display text never fails a page."""
    try:
        from .routes import audit
        return audit.local_model_name(model)
    except Exception:  # noqa: BLE001
        return str(model or "") or "Gemma 4"


def provenance(prov: dict | None) -> dict | None:
    """Who produced a language-task result and which checks it passed - data for the UI's provenance pills
    (same logic as cockpit.data.provenance_pills). Tones: navy, neutral, warn, pass, fail. The time pills are the
    model call as llm.run_json stores it in the result: 'model N s' is the call whose answer was used (``call_s``),
    'LLM attempt N s' the call whose answer was not (``attempt_s``: it failed or the checks rejected it). A result
    stored before these were recorded shows its task time (``latency_s``). A page's own total stays separate. The local
    model reads as the Studio names it ('Gemma 4 12B'; the stored model id stays 'gemma4:12b')."""
    if not prov:
        return None
    used = prov.get("provider")
    model = prov.get("model") or ""
    fb = prov.get("fallback_reason")
    task_s, call_s, attempt_s = prov.get("latency_s", 0), prov.get("call_s"), prov.get("attempt_s")
    who = (f"{local_model_name(model)} · local Ollama" if used == "ollama"
           else f"{llm.gemini_display_name(model)} · Gemini API (cloud)" if used == "gemini"
           else "deterministic rules" + (" (fallback)" if fb else ""))
    pills = [{"text": f"LLM: {who}", "tone": "navy" if used != "rules" else "neutral"}]
    if fb:          # e.g. "Gemini 3.6 Flash (cloud) not used: no answer within 30 s"; the time is the failed attempt
        pills.append({"text": f"{attempted_label(prov)} not used: {short_reason(fb)}", "tone": "warn"})
        pills.append({"text": f"LLM attempt {task_s if attempt_s is None else attempt_s} s", "tone": "neutral"})
    if used != "rules":     # a model answered (also after a failed attempt, should a task ever try a second model)
        pills.append({"text": f"model {task_s if call_s is None else call_s} s", "tone": "neutral"})
    pills += [{"text": "JSON schema valid" if prov.get("schema_valid") else "schema invalid",
               "tone": "pass" if prov.get("schema_valid") else "fail"},
              {"text": "rule checks passed" if not prov.get("rule_errors") else f"{len(prov['rule_errors'])} rule error{'s' if len(prov['rule_errors']) != 1 else ''}",
               "tone": "pass" if not prov.get("rule_errors") else "warn"}]
    return {"provider": used, "model": model, "who": who, "latency_s": prov.get("latency_s"), "call_s": call_s,
            "attempt_s": attempt_s, "fallback_reason": fb, "requested": prov.get("requested"),
            "schema_valid": prov.get("schema_valid"), "rule_errors": prov.get("rule_errors") or [], "pills": pills}


# ----------------------------------------------------------------------------- ledger records for the browser
def record_view(rec: dict) -> dict:
    """A ledger record shaped for the UI: seq, time, event, actor text, one-line summary, hashes. Actor and summary
    are the Studio's display text (:mod:`api.routes.audit`: 'LabelTwin', plain plurals, clause labels)."""
    from .routes import audit
    a = rec.get("actor")
    return {"seq": rec.get("seq"), "ts": rec.get("ts"), "event": rec.get("event"), "actor": audit.actor_text(rec),
            "actor_type": (a if isinstance(a, dict) else {}).get("type"), "summary": audit.summary(rec),
            "hash": rec.get("hash"), "prev_hash": rec.get("prev_hash"), "payload": rec.get("payload", {})}
