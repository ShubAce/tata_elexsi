"""Cached, state-aware read access for the cockpit (engine output under ``out/``; never writes).

Every expensive loader takes a *state signature* argument: the size and modification time of the
hash-chained ledger and of the runtime state files. Every engine action appends to the ledger, so
the caches refresh by themselves after a recompile, an approval or a demo reset.
"""
from __future__ import annotations

import io
import re
from collections import Counter
from pathlib import Path

import pandas as pd
import streamlit as st
from PIL import Image

from labeltwin import config as C
from labeltwin import graph, ledger, llm, masterdata, regwatch

PROVIDER_LABELS = {"ollama": "gemma4:12b (local)", "rules": "Rules only (no LLM)", "gemini": "Gemini API (cloud)"}


def provider_label(pid: str) -> str:
    """Sidebar label. Stable on purpose: Streamlit rebuilds a selectbox whose option labels change and resets its
    value, so the Gemini model chosen in the Studio is shown under the box, not in this label."""
    return PROVIDER_LABELS.get(pid, pid)


def local_provider() -> str:
    """The choice when the chosen provider is no longer offered: Gemma 4 when Ollama answers, else the rules - never
    the cloud model."""
    o = ollama_status()
    base = o["model"].split(":")[0]
    return "ollama" if o["up"] and any(m.split(":")[0] == base for m in o["models"]) else "rules"


def provider() -> str:
    """LLM provider chosen in the sidebar (session), default: the shared default (the Studio's choice, else the
    llm-probe recommendation)."""
    return st.session_state.get("provider") or llm.default_provider()


def _short_reason(fb: str, limit: int = 60) -> str:
    """Same as api.core.short_reason: without "Gemini <kind>: " and Google's detail after " — ", cut when long."""
    text = re.sub(r"^Gemini [a-z_]+: ", "", str(fb or "").strip()).split(" — ")[0].strip()
    if len(text) > limit and ":" in text:
        text = text.split(":")[0].strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _attempted_label(prov: dict) -> str:
    """Same as api.core.attempted_label: "Gemini 3.6 Flash (cloud)", "gemma4:12b (local)"; older records: provider."""
    req, model = prov.get("requested"), prov.get("attempted_model")
    if req == "gemini" and model:
        return f"{llm.gemini_display_name(model)} (cloud)"
    if req == "ollama" and model:
        return f"{model} (local)"
    return PROVIDER_LABELS.get(req, req or "LLM")


def provenance_pills(prov: dict | None) -> str:
    """Pills describing who produced a language-task result and which checks it passed (as api.core.provenance)."""
    from . import ui
    if not prov:
        return ""
    used = prov.get("provider")
    model = prov.get("model") or ""
    fb = prov.get("fallback_reason")
    who = f"{model} · local Ollama" if used == "ollama" else f"{llm.gemini_display_name(model)} · Gemini API (cloud)" \
        if used == "gemini" else "deterministic rules" + (" (fallback)" if fb else "")
    out = [ui.pill(f"LLM: {who}", "navy" if used != "rules" else "neutral")]
    if fb:          # the model that was asked and why it was not used; the time is the failed attempt
        out.append(ui.pill(f"{_attempted_label(prov)} not used: {_short_reason(fb)}", "warn"))
        out.append(ui.pill(f"LLM attempt {prov.get('latency_s', 0)} s", "neutral"))
    elif used != "rules":
        out.append(ui.pill(f"model {prov.get('latency_s', 0)} s", "neutral"))
    out += [ui.pill("JSON schema valid" if prov.get("schema_valid") else "schema invalid",
                    "pass" if prov.get("schema_valid") else "fail"),
            ui.pill("rule checks passed" if not prov.get("rule_errors") else f"{len(prov['rule_errors'])} rule errors",
                    "pass" if not prov.get("rule_errors") else "warn")]
    return " ".join(out)


AGENTS = (  # (name, what it does, actor-id prefix in the ledger)
    ("Reg-Watch", "regulatory notice → validated rule delta", "Reg-Watch agent"),
    ("Impact", "graph traversal → affected labels and actions", "Impact agent"),
    ("Author (GenAI)", "prompt → change request; drafts new phrases", "Author agent"),
    ("Design", "constraint layout → PDF + PNG + Label-BOM", "Design agent"),
    ("Translate", "Translation QA (termbase, placeholders, fit)", "Translate agent"),
    ("Verify", "blind verification of the artwork + redline", "Verify agent"),
)


def _stat(p: Path) -> str:
    try:
        s = p.stat()
        return f"{p.name}:{s.st_size}:{s.st_mtime_ns}"
    except OSError:
        return f"{p.name}:-"


def state_sig() -> str:
    """Signature of the demo state (ledger + runtime state files)."""
    files = [C.LEDGER_PATH] + (sorted(C.STATE_DIR.glob("*")) if C.STATE_DIR.exists() else [])
    return "|".join(_stat(p) for p in files)


def file_sig(path: Path | str) -> str:
    return _stat(Path(path))


# ----------------------------------------------------------------------------- portfolio
@st.cache_data(show_spinner=False, max_entries=8)
def portfolio(sig: str) -> list[dict]:
    """One row per label variant: latest version, artifacts, Label-BOM facts and verification result."""
    md = masterdata.load()
    rows = []
    for vid in md.variants():
        sku, mk, pk = C.split_variant(vid)
        rec = md.skus[sku]
        row = {"variant_id": vid, "sku": sku, "market": mk, "pack": pk, "ref": rec.ref,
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
                       rule_packs=b["rule_packs"], png=str(d / f"{ver}.png"), pdf=str(d / f"{ver}.pdf"))
            vp = d / f"{ver}_verify.json"
            if vp.exists():
                rep = C.read_json(vp)
                row.update(verdict=rep["verdict"], risk=rep["risk_score"], counts=rep["counts"],
                           verdict_note=rep.get("verdict_note"), mdr=rep.get("mdr_23_2"),
                           evaluated_on=rep.get("evaluated_on"), verify_png=str(d / f"{ver}_verify.png"))
        rows.append(row)
    return rows


@st.cache_data(show_spinner=False, max_entries=8)
def bom(vid: str, sig: str) -> dict | None:
    p = C.label_dir(vid) / "label_bom.json"
    return C.read_json(p) if p.exists() else None


# ----------------------------------------------------------------------------- ledger
@st.cache_data(show_spinner=False, max_entries=8)
def ledger_records(sig: str) -> list[dict]:
    """Well-formed ledger records (a damaged line is reported by :func:`chain`, never raised here)."""
    try:
        return ledger.read()
    except OSError:
        return []


@st.cache_data(show_spinner=False, max_entries=8)
def chain(sig: str) -> dict:
    """Chain check (incl. the anchor file); an unreadable file is reported as BROKEN at record 0 instead of
    crashing the page."""
    try:
        return ledger.verify_chain()
    except Exception as exc:  # noqa: BLE001 - the cockpit must always render the integrity status
        return {"ok": False, "count": 0, "head": "unreadable", "first_bad_index": 0,
                "problems": [{"index": 0, "issue": f"ledger unreadable: {exc}"}], "anchors": {"count": 0}}


@st.cache_data(show_spinner=False, max_entries=4)
def artifacts(sig: str) -> dict:
    """Every e-signed label version on disk is the signed file (sha256 in the approval record)."""
    from labeltwin import integrity
    try:
        return integrity.verify_artifacts()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "checked": 0, "problems": [{"issue": f"integrity check failed: {exc}"}]}


@st.cache_data(show_spinner=False, max_entries=8)
def agent_activity(sig: str) -> list[dict]:
    """Ledger events per agent (count + last timestamp) and the number of human e-signatures."""
    recs = ledger_records(sig)
    out = []
    for name, role, prefix in AGENTS:
        mine = [r for r in recs if r.get("actor", {}).get("type") == "agent"
                and str(r["actor"].get("id", "")).startswith(prefix)]
        out.append({"agent": name, "role": role, "events": len(mine),
                    "kinds": dict(Counter(r["event"] for r in mine)), "last": mine[-1]["ts"] if mine else None})
    return out


# ----------------------------------------------------------------------------- knowledge graph
@st.cache_resource(show_spinner=False, max_entries=2)
def kg(sig: str):
    """Label Knowledge Graph built from master data, active rule packs, Label-BOMs and ledger."""
    return graph.build()


# ----------------------------------------------------------------------------- evaluation
EVAL = C.OUT / "eval" / "summary.json"
PER_CLASS = C.OUT / "eval" / "per_class.csv"


@st.cache_data(show_spinner=False, max_entries=4)
def _json(path: str, sig: str):
    return C.read_json(path)


def eval_summary() -> dict | None:
    return _json(str(EVAL), file_sig(EVAL)) if EVAL.exists() else None


@st.cache_data(show_spinner=False, max_entries=4)
def per_class(sig: str) -> pd.DataFrame:
    return pd.read_csv(PER_CLASS)


def per_class_df() -> pd.DataFrame | None:
    return per_class(file_sig(PER_CLASS)) if PER_CLASS.exists() else None


# ----------------------------------------------------------------------------- misc
@st.cache_data(show_spinner=False, max_entries=4)
def notices(sig: str) -> list[dict]:
    return regwatch.list_notices()


def notices_now() -> list[dict]:
    return notices("|".join(_stat(p) for p in sorted(regwatch.NOTICES.glob("RW-*.md"))))


@st.cache_data(ttl=20, show_spinner=False)
def ollama_status() -> dict:
    """Is the local Ollama server answering (1.5 s timeout)? Cached for 20 s."""
    tags = llm.ollama_tags(timeout=1.5)
    return {"up": tags is not None, "models": tags or [], "model": llm.OLLAMA_MODEL}


@st.cache_data(show_spinner=False, max_entries=300)
def thumb(path: str, width: int, sig: str) -> bytes:
    """Down-scaled PNG for galleries (keeps the browser payload small)."""
    im = Image.open(path).convert("RGB")
    h = max(1, int(im.height * width / im.width))
    buf = io.BytesIO()
    im.resize((width, h), Image.LANCZOS).save(buf, "PNG", optimize=True)
    return buf.getvalue()


def image_bytes(path: str | Path, width: int | None = None) -> bytes | None:
    """PNG bytes of an engine image (paths relative to the project root are resolved), optionally down-scaled."""
    p = Path(path)
    if not p.is_absolute():
        p = C.ROOT / p
    if not p.exists():
        return None
    return thumb(str(p), width, file_sig(p)) if width else p.read_bytes()


def rel(path: str | Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(C.ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)
