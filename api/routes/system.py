"""Shell data for every Studio page: live demo state (sidebar), language-model providers, demo reset."""
from __future__ import annotations

import contextlib
import threading
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from labeltwin import config as C
from labeltwin import llm, state

from .. import core, jobs
from .cockpit import eu_label_fields

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/state")
def demo_state() -> dict:
    """Sidebar panel: adopted symbol packs, change status C1-C3, ledger integrity, LLM providers."""
    sig = core.state_sig()
    act = state.active()
    packs = act.get("symbol_pack", {})
    chg = state.changes()
    changes = []
    for cid in ("C1", "C2", "C3"):
        rec = chg.get(cid)
        st_ = "open" if not rec else "done" if str(rec.get("status", "")).startswith("approved") else "implemented"
        changes.append({"id": cid, "status": st_, "raw": (rec or {}).get("status")})
    ch = core.chain(sig)
    for pause in (0.25, 0.6):  # an append in flight (record written, anchor not yet) reads as broken: re-check first
        if ch.get("ok"):
            break
        time.sleep(pause)
        core.chain.cache_clear()
        sig = core.state_sig()
        ch = core.chain(sig)
    return {"sig": sig, "symbol_packs": packs,
            # EU labels in force (released) + the new versions awaiting release (gate 3), None when nothing waits
            **eu_label_fields(),
            "changes": changes,
            "ledger": {"ok": ch.get("ok"), "count": ch.get("count"), "first_bad_index": ch.get("first_bad_index"),
                       "head": ch.get("head")},
            "providers": core.providers(), "default_provider": core.resolve_provider(None),
            "ollama": core.ollama_status(), "gemini": llm.gemini_status(), "synthetic_notice": C.SYNTHETIC_NOTICE}


class LLMChoice(BaseModel):
    provider: str | None = None        # ollama | gemini | rules - becomes the default for new browsers
    gemini_model: str | None = None    # a model id from GET /state -> gemini.models


@router.post("/llm")
def choose_llm(body: LLMChoice) -> dict:
    """Remember the language model chosen in the Studio (out/llm/settings.json - environment, kept by a demo reset).
    A Gemini model must be one the key can use (listed by the last probe and not out of quota)."""
    ids = {p["id"] for p in core.providers()}
    if body.provider is not None and body.provider not in ids:
        raise HTTPException(400, f"unknown or unavailable provider '{body.provider}' (available: {', '.join(sorted(ids))})")
    if body.gemini_model is not None:
        if not llm.gemini_configured():
            raise HTTPException(409, _no_gemini())
        rows = {r["id"]: r for r in llm.gemini_status()["models"]}
        known = set(rows) | {m for m, _n, _x in llm.GEMINI_CATALOG} | {llm.selected_gemini_model()}
        if body.gemini_model not in known:      # before the first model check only the catalog is known
            raise HTTPException(400, f"unknown Gemini model '{body.gemini_model}'")
        row = rows.get(body.gemini_model) or {}
        if row.get("kind") in ("quota", "retired", "auth"):
            raise HTTPException(409, f"{row.get('label', body.gemini_model)} cannot be used with this key: {row.get('error')}")
    llm.write_settings(default_provider=body.provider, gemini_model=body.gemini_model)
    return {"default_provider": core.resolve_provider(None), "providers": core.providers(), "gemini": llm.gemini_status()}


def _no_gemini() -> str:
    """Why Gemini cannot be chosen or checked (409 text)."""
    if llm.gemini_switched_off():
        return "Gemini switched off (LABELTWIN_GEMINI=off) — start the API without it to use Gemini"
    return "no Gemini API key configured — add GEMINI_API_KEY to web/.env"


_PROBE = {"t": 0.0, "lock": threading.Lock()}


@router.post("/llm/probe")
def probe_llm() -> dict:
    """Re-check which Gemini models answer on this key (one short request per model, all at once, about 20 s).
    At most once a minute after a check in which Google answered for a model: free-tier quotas are small. A check that
    failed before (model list refused, every connection dropped) can be repeated at once; its error is in
    gemini.probe_error or the rows (kind "network"). Never an HTTP 500 for a network error."""
    if not llm.gemini_configured():
        raise HTTPException(409, _no_gemini())
    if not _PROBE["lock"].acquire(blocking=False):
        raise HTTPException(409, "a model check is already running")
    try:
        if time.time() - _PROBE["t"] < 60:
            raise HTTPException(429, "models were checked less than a minute ago")
        try:
            res = llm.probe_gemini(timeout_s=20)
        except Exception as exc:  # noqa: BLE001 - llm records network failures itself; anything else: a clean 502
            raise HTTPException(502, llm.scrub_secret(f"the model check failed ({type(exc).__name__}: {exc})")) from None
        # Google answered for at least one model (requests may have counted against the quota): the next check in a
        # minute at the earliest. A check whose model list failed or whose every connection dropped can be repeated.
        if any(r.get("kind") != "network" for r in res.get("models") or []):
            _PROBE["t"] = time.time()
    finally:
        _PROBE["lock"].release()
    return {"default_provider": core.resolve_provider(None), "providers": core.providers(), "gemini": llm.gemini_status()}


@router.post("/reset")
def reset_demo() -> dict:
    """Rebuild the 45 baseline v1 labels, the knowledge graph and a fresh ledger (out/eval is kept); ~10-20 s.
    The reset deletes out/labels, out/graph, ...: the background cache warm-up is stopped first (on Windows a file
    another process holds open cannot be deleted) and stays stopped while the job runs."""
    hold = getattr(core, "hold_warmup", None) or contextlib.nullcontext   # dev hot reload: api/core.py may be older
    with hold():
        return jobs.start_cli("reset", None, label="Reset demo to baseline", timeout=300)


@router.get("/showcase")
def showcase() -> dict:
    """Landing-page facts, all measured by the engine (no marketing numbers): the portfolio, real label thumbnails,
    the seeded-defect evaluation headline, the measured showcase change C1 and the throughput projection."""
    sig = core.state_sig()
    rows = core.portfolio(sig)
    verdicts: dict[str, int] = {}
    for r in rows:
        verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
    # interleave markets / pack levels so a wall of thumbnails shows the variety
    order = sorted(rows, key=lambda r: (["UNIT", "BOX", "SHIPPER"].index(r["pack"]) if r["pack"] in ("UNIT", "BOX", "SHIPPER") else 9,
                                        r["sku"], r["market"]))
    thumbs = [{"id": r["variant_id"], "market": r["market"], "pack": r["pack"], "verdict": r["verdict"],
               "thumb": r["png_thumb"], "png": r["png_url"]} for r in order]
    ev = core.eval_summary() or {}
    gate = ev.get("gate", {})
    crit = ev.get("critical_main", {})
    cases = ev.get("cases", {})
    c1 = (ev.get("showcase_changes") or {}).get("C1", {})
    tp = ev.get("throughput", {})
    ch = core.chain(sig)
    return {
        "portfolio": {"labels": len(rows), "markets": sorted({r["market"] for r in rows}),
                      "packs": sorted({r["pack"] for r in rows}), "skus": len({r["sku"] for r in rows}),
                      "verdicts": verdicts},
        "thumbs": thumbs,
        "eval": {"labels": cases.get("total"), "defective": cases.get("defective"), "clean": cases.get("clean"),
                 "classes": len(ev.get("per_class", []) or []) or None,
                 "critical_n": crit.get("n"), "critical_caught": crit.get("caught"),
                 "critical_recall_lb": gate.get("critical_recall_lower_bound_observed"),
                 "gate": gate.get("critical_recall_lower_bound"), "passed_label_level": gate.get("passed_label_level"),
                 "passed_artwork_level": gate.get("passed_artwork_level"),
                 "false_alarm_ub": gate.get("false_alarm_upper_bound_observed"), "scope": gate.get("scope")},
        "change": {"id": c1.get("change_id"), "change_order": c1.get("change_order"), "type": c1.get("type"),
                   "affected": c1.get("affected_variants"), "of": len(rows),
                   "by_pack_level": c1.get("by_pack_level"), "machine_s": (c1.get("machine_time_s") or {}).get("total"),
                   "verdicts": c1.get("new_versions_verdicts"), "stock": (c1.get("stock") or {}).get("labels_on_hand"),
                   "use_up_until": (c1.get("stock") or {}).get("use_up_until")},
        "throughput": {"compile_s_per_label": tp.get("compile_s_per_label_1_worker"),
                       "verify_s_per_label": tp.get("verify_s_per_label_1_worker"),
                       "projection": tp.get("projection")},
        "ledger": {"ok": ch.get("ok"), "count": ch.get("count"),
                   "tail": [{k: v for k, v in core.record_view(r).items() if k in ("seq", "event", "actor", "hash", "ts")}
                            for r in core.ledger_records(sig)[-6:]]},
        "classes": [{"cls": c.get("class"), "title": c.get("title"), "severity": c.get("severity"),
                     "group": c.get("group"), "recall": c.get("recall"), "lb": c.get("lower_95_one_sided")}
                    for c in (ev.get("per_class") or [])],
        "artefacts": {k: core.file_url(C.ROOT / "docs" / "labels" / f, w) for k, f, w in (
            ("v1", "01_EU_BOX_MTC-PB-3015_v1_EC-REP_ISO15223-1-2021.png", 1400),
            ("v2", "01_EU_BOX_MTC-PB-3015_v2_EU-REP_ISO15223-1-2021-A1-2025.png", 1400),
            ("redline", "02_REDLINE_C1_EU_BOX_MTC-PB-3015_v1_to_v2.png", 1400),
            ("inspected", "05_VERIFY_annotated_defective_EU_BOX_upload.png", 1200))},
        "synthetic_notice": C.SYNTHETIC_NOTICE,
    }
