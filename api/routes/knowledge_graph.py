"""Knowledge graph page - "why does this element exist?".

Read-only views over the Label Knowledge Graph (``core.kg``: master data, the active rule packs, the compiled
Label-BOMs and the ledger's e-signatures), cached on the demo-state signature like every other read:

* ``GET /overview``  label variants to pick from, the default focus and whole-graph statistics;
* ``GET /graph``     the neighbourhood of ONE printed element of ONE variant, built like screens/2: requiring
                     clauses (+ rule pack) -> element -> source records, the rendered symbol / phrase version (+ the
                     same ISO 15223-1 symbol in the other symbol-pack version, dashed), risk controls, the label it
                     appears on (artwork + the printed slot) -> the latest e-signatures. Every node carries its reach
                     across the portfolio (graph traversal), so the inspector can answer "what else depends on it?";
* ``GET /bom``       the variant's Label-BOM (latest version) incl. the written not-applicable justifications;
* ``GET /node``      any graph node with its attributes and reach.
"""
from __future__ import annotations

import functools
import json
from collections import Counter
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from PIL import Image

from labeltwin import config as C
from labeltwin import graph, state

from .. import core

router = APIRouter(prefix="/api/knowledge-graph", tags=["knowledge-graph"])

DEFAULT_VARIANT = "MTC-PB-3015_EU_BOX"
DEFAULT_ELEMENT = "authorised_rep"
PACK_NAMES = {"UNIT": "Unit", "BOX": "Box", "SHIPPER": "Shipper"}
REACH_EDGE = {"SourceRecord": "SOURCED_FROM", "Symbol": "RENDERS", "Phrase": "RENDERS", "RiskControl": "MITIGATES"}


# ----------------------------------------------------------------------------- small helpers
def _text(v: Any) -> str:
    """Printed / master-data values as display text (the graph keeps non-string values as JSON)."""
    if v is None:
        return ""
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)


def _jsonable(d: dict) -> dict:
    """Node attributes as plain JSON (sets/tuples -> lists, unknown objects -> str)."""
    return json.loads(json.dumps(d, ensure_ascii=False, default=str))


def _split_source(sid: str) -> dict:
    """'MDM:organisations.yaml#REC/field' -> system, file, record, field (like screens/2 parse_source)."""
    system, _, rest = sid.partition(":")
    file, _, rf = rest.partition("#")
    record, _, fld = rf.partition("/")
    return {"system": system, "file": file, "record": record, "field": fld}


def _pack_label(pack: str | None) -> str:
    return (pack or "").replace("@", " ")


def _glyph(g: str | None) -> str:
    return (g or "").upper().replace("_", " ")


def _phrase_list(p: Any) -> list[dict]:
    return p if isinstance(p, list) else [p] if p else []


def _variants(sig: str) -> list[dict]:
    """Compiled label variants (portfolio rows that have a Label-BOM)."""
    return [r for r in core.portfolio(sig) if r.get("latest")]


@functools.lru_cache(maxsize=4)
def _ledger_index(sig: str) -> dict[int, dict]:
    return {int(r["seq"]): r for r in core.ledger_records(sig) if r.get("seq") is not None}


@functools.lru_cache(maxsize=256)
def _png_size(path: str, fsig: str) -> tuple[int, int] | None:  # noqa: ARG001 - fsig keys the cache
    try:
        with Image.open(path) as im:
            return im.size
    except OSError:
        return None


def _label_art(vid: str, ver: str, bv: dict) -> dict | None:
    """Artwork URLs (full, thumbnail, high-res preview) and the label size in mm (PNG at its DPI)."""
    png = C.label_dir(vid) / f"{ver}.png"
    size = _png_size(str(png), core.file_sig(png))
    if not size:
        return None
    dpi = float((bv.get("artifacts") or {}).get("png_dpi") or C.RASTER_DPI)
    return {"png": core.file_url(png), "thumb": core.file_url(png, 480), "hi": core.file_url(png, 1400),
            "pdf": core.file_url(C.label_dir(vid) / f"{ver}.pdf"),
            "width_mm": round(size[0] / dpi * 25.4, 2), "height_mm": round(size[1] / dpi * 25.4, 2),
            "px": [size[0], size[1]]}


def _bbox_pct(bb: list | None, art: dict | None) -> dict | None:
    """Printed slot [x0, y0, x1, y1] in mm (top-left origin) -> percentages of the artwork."""
    if not bb or not art or len(bb) != 4:
        return None
    w, h = art["width_mm"], art["height_mm"]
    x0, y0, x1, y1 = (float(v) for v in bb)

    def pct(v: float, of: float) -> float:
        return round(max(0.0, min(100.0, 100.0 * v / of)), 3)

    return {"x": pct(x0, w), "y": pct(y0, h), "w": pct(x1 - x0, w), "h": pct(y1 - y0, h)}


# ----------------------------------------------------------------------------- reach (graph traversal)
def _reach(G, elements) -> dict:
    els = set(elements)
    variants = sorted({G.nodes[e]["variant"] for e in els})
    by_market = Counter(C.split_variant(v)[1] for v in variants)
    return {"elements": len(els), "labels": len(variants),
            "by_market": {m: by_market.get(m, 0) for m in C.MARKETS}}


@functools.lru_cache(maxsize=4)
def _released_glyphs(sig: str) -> dict[tuple[str, str], dict[str, str]]:
    """(symbol ref, glyph) -> {variant: version} over the RELEASED label versions: per variant the newest version that
    no unreleased change made (the baseline v1 is released; a change's versions are released with its approval).
    The graph holds the latest versions only, so a symbol the new versions replaced is still found here while the
    released labels print it."""
    pending: dict[str, set[str]] = {}
    for rec in state.changes().values():
        if str(rec.get("status", "")).startswith("approved"):
            continue
        for vid, vs in ((rec.get("result") or {}).get("versions") or {}).items():
            if len(vs) > 1 and vs[1]:
                pending.setdefault(vid, set()).add(str(vs[1]))
    out: dict[tuple[str, str], dict[str, str]] = {}
    for row in _variants(sig):
        vid = row["variant_id"]
        b = core.bom(vid, sig) or {}
        vers = sorted(b.get("versions") or {}, key=lambda v: int(v[1:]) if v[1:].isdigit() else 0)
        rel = next((v for v in reversed(vers) if v not in pending.get(vid, set())), None)
        for e in ((b.get("versions") or {}).get(rel) or {}).get("elements", []) if rel else []:
            sym = e.get("symbol") or {}
            ref = sym.get("ref") or str(sym.get("symbol_id") or "").replace("ISO 15223-1 ", "")
            if ref and sym.get("glyph"):                 # keyed like the graph's Symbol nodes: ("5.1.2", "ec_rep")
                out.setdefault((ref, sym["glyph"]), {})[vid] = rel
    return out


@functools.lru_cache(maxsize=2)
def _accepted_glyphs(sig: str) -> dict[str, dict]:  # noqa: ARG001 - cache key
    """glyph -> its acceptance window from the active rule packs (``accepted_symbol_versions``, e.g. EC REP)."""
    from labeltwin import masterdata
    from labeltwin.rules import RuleEngine, load_active
    out: dict[str, dict] = {}
    try:
        eng = RuleEngine(masterdata.load(), load_active())
    except Exception:  # noqa: BLE001 - the reach still renders without the window
        return out
    for rp in eng.packs.values():
        for cl in rp.clauses:
            for g, acc in ((cl.params or {}).get("accepted_symbol_versions") or {}).items():
                out.setdefault(g, dict(acc or {}))
    return out


def _symbol_released(G, n: str, sig: str) -> dict:
    """Released label versions that print this symbol version, and its acceptance window if a rule pack sets one."""
    s = G.nodes[n]
    vs = _released_glyphs(sig).get((s.get("symbol"), s.get("glyph")), {})
    mk = Counter(C.split_variant(v)[1] for v in vs)
    acc = _accepted_glyphs(sig).get(str(s.get("glyph")), {})
    basis = str(acc.get("basis") or "")
    return {"released": {"labels": len(vs), "by_market": {m: mk.get(m, 0) for m in C.MARKETS},
                         "versions": dict(Counter(vs.values()))},
            "accepted_until": str(acc["accepted_until"]) if acc.get("accepted_until") else None,
            "accepted_note": "to be confirmed by RA" if "to be confirmed by RA" in basis else None}


def _reach_of(G, n: str, sig: str | None = None) -> dict | None:
    """How far a node reaches across the latest label versions of the portfolio (a symbol also: the released
    versions that print it)."""
    t = G.nodes[n].get("type")
    if t == "Clause":
        return _reach(G, [v for _, v, k in G.out_edges(n, keys=True) if k == "REQUIRES"])
    if t in REACH_EDGE:
        r = _reach(G, [u for u, _, k in G.in_edges(n, keys=True) if k == REACH_EDGE[t]])
        if t == "Symbol":
            r["any_version_labels"] = graph.impacted_by_symbol(G, G.nodes[n]["symbol"])["variant_count"]
            r.update(_symbol_released(G, n, sig or core.state_sig()))
        return r
    if t == "Approval":
        labels = [G.nodes[u]["label"] for u, _, k in G.in_edges(n, keys=True) if k == "APPROVED_BY"]
        mk = Counter(C.split_variant(v)[1] for v in labels)
        return {"elements": None, "labels": len(set(labels)), "by_market": {m: mk.get(m, 0) for m in C.MARKETS}}
    if t == "LabelVariant":
        els = [u for u, _, k in G.in_edges(n, keys=True) if k == "APPEARS_ON"]
        mk = C.split_variant(G.nodes[n]["label"])[1]
        return {"elements": len(els), "labels": 1, "by_market": {m: int(m == mk) for m in C.MARKETS}}
    if t == "RulePack":
        clauses = [u for u, _, k in G.in_edges(n, keys=True) if k == "PART_OF"]
        els = [v for c in clauses for _, v, k in G.out_edges(c, keys=True) if k == "REQUIRES"]
        return {**_reach(G, els), "clauses": len(clauses)}
    return None


# ----------------------------------------------------------------------------- node views
def _clause_view(G, n: str) -> dict:
    c = G.nodes[n]
    pk = next((p for _, p, k in G.out_edges(n, keys=True) if k == "PART_OF"), None)
    pd = G.nodes[pk] if pk else {}
    pack = pd.get("label") or c.get("pack")
    return {"id": n, "type": "Clause", "title": c.get("ref") or c.get("label"),
            "subtitle": " · ".join(x for x in (_pack_label(pack), c.get("severity")) if x),
            "meta": {"clause_id": c.get("label"), "ref": c.get("ref"), "title": c.get("title"),
                     "severity": c.get("severity"), "pack": pack, "pack_title": pd.get("title"),
                     "pack_status": pd.get("status"), "pack_effective_from": pd.get("effective_from"),
                     "requires": list(c.get("requires") or []), "check": c.get("check"),
                     "applies_if": c.get("applies_if"), "na_justification": c.get("na_justification"),
                     "pseudo": pk is None}}


def _source_view(G, n: str) -> dict:
    s = G.nodes[n]
    parts = _split_source(s.get("label", ""))
    return {"id": n, "type": "SourceRecord", "title": parts["field"] or s.get("label"),
            "subtitle": " · ".join(x for x in (parts["system"], parts["file"], parts["record"]) if x),
            "meta": {**parts, "source_id": s.get("label"), "value": s.get("value")}}


def _symbol_view(G, n: str, other: bool = False) -> dict:
    s = G.nodes[n]
    glyph = _glyph(s.get("glyph"))
    return {"id": n, "type": "Symbol", "title": f"{s.get('symbol')} · {glyph}",
            "subtitle": ("other version · " if other else "") + str(s.get("pack", "")).replace("ISO15223-1", "ISO 15223-1"),
            "dashed": other,
            "meta": {"symbol": s.get("symbol"), "glyph": s.get("glyph"), "glyph_label": glyph, "title": s.get("title"),
                     "pack": s.get("pack"), "defined_in": s.get("defined_in"), "other_version": other}}


def _phrase_view(G, n: str, version: Any = None) -> dict:
    p = G.nodes[n]
    lang = p.get("lang")
    ver = version or p.get("version", 1)
    return {"id": n, "type": "Phrase", "title": f"{p.get('phrase')} [{lang}] v{ver}",
            "subtitle": p.get("text") or "",
            "meta": {"phrase": p.get("phrase"), "lang": lang, "language_neutral": lang == "xx", "version": ver,
                     "library_version": p.get("version", 1), "status": p.get("status"), "text": p.get("text")}}


def _risk_view(G, n: str) -> dict:
    r = G.nodes[n]
    return {"id": n, "type": "RiskControl", "title": r.get("label"), "subtitle": r.get("hazard") or "",
            "meta": {"risk_control": r.get("label"), "hazard": r.get("hazard"), "control": r.get("control")}}


def _variant_view(G, n: str, ver: str | None = None) -> dict:
    v = G.nodes[n]
    vid = v.get("label")
    sku, mk, pk = C.split_variant(vid)
    market = G.nodes.get(f"Market:{mk}", {})
    level = G.nodes.get(f"PackLevel:{pk}", {})
    ver = ver or v.get("latest")
    return {"id": n, "type": "LabelVariant", "title": vid,
            "subtitle": " · ".join(x for x in (v.get("label_part_no"), ver) if x),
            "meta": {"variant_id": vid, "sku": sku, "market": mk, "market_name": market.get("name"), "pack": pk,
                     "pack_name": PACK_NAMES.get(pk, pk), "pack_level_name": level.get("name"),
                     "barcode": level.get("barcode"), "label_part_no": v.get("label_part_no"), "version": ver,
                     "versions": list(v.get("versions") or []), "symbol_pack": v.get("symbol_pack"),
                     "on_hand": v.get("on_hand"), "languages": list(market.get("languages") or [])}}


def _signed_version(rec: dict | None, vid: str) -> str | None:
    """Which label version an approval record signed for this variant (per-variant map, else the batch version)."""
    p = (rec or {}).get("payload", {})
    vs = p.get("versions")
    if isinstance(vs, dict) and vid in vs:
        return str(vs[vid])
    v = p.get("version")
    return str(v) if v else None


def _approval_view(G, n: str, vid: str | None, ver: str | None, recs: dict[int, dict]) -> dict:
    a = G.nodes[n]
    seq = a.get("ledger_seq")
    rec = recs.get(int(seq)) if seq is not None else None
    actor = (rec or {}).get("actor", {})
    sig = actor.get("signature", {}) or {}
    p = (rec or {}).get("payload", {})
    role = sig.get("role") or actor.get("role") or a.get("label") or ""
    short = "RA" if "Regulatory" in role else "QA" if "Quality" in role else (role or "E-signature")
    change = next((G.nodes[c]["label"] for _, c, k in G.out_edges(n, keys=True) if k == "FOR_CHANGE"), None)
    signed = _signed_version(rec, vid) if vid else None
    return {"id": n, "type": "Approval", "title": f"{short} e-signature",
            "subtitle": f"ledger #{seq}" + (f" · {change}" if change else ""),
            "meta": {"role": role, "role_short": short, "signed_by": sig.get("signed_by") or actor.get("id"),
                     "meaning": a.get("meaning") or sig.get("meaning"), "ts": a.get("ts"), "ledger_seq": seq,
                     "ledger_hash": a.get("ledger_hash"), "method": sig.get("method"), "change_id": change,
                     "change_order": p.get("change_order"), "signed_version": signed,
                     "matches_version": (signed == ver) if (signed and ver) else None,
                     "note": p.get("note")}}


def _element_view(G, n: str, bom_el: dict | None, art: dict | None) -> dict:
    d = G.nodes[n]
    rendered = _text(d.get("rendered"))
    bb = (bom_el or {}).get("slot_bbox_mm")
    return {"id": n, "type": "Element", "title": d.get("label"), "subtitle": rendered,
            "meta": {"element_id": d.get("label"), "element_type": d.get("element_type"), "version": d.get("version"),
                     "variant": d.get("variant"), "value": _text(d.get("value")), "rendered": rendered,
                     "content_hash": d.get("content_hash"), "approval_status": d.get("approval_status"),
                     "printed": bool(d.get("printed")), "slot": (bom_el or {}).get("printed_in_slot"),
                     "bbox_mm": bb, "bbox_pct": _bbox_pct(bb, art)}}


def _generic_view(G, n: str) -> dict:
    d = G.nodes[n]
    return {"id": n, "type": d.get("type", "?"), "title": str(d.get("label", n)), "subtitle": str(d.get("title") or d.get("name") or ""),
            "meta": _jsonable({k: v for k, v in d.items() if k not in ("type",)})}


def _view(G, n: str, sig: str) -> dict:
    t = G.nodes[n].get("type")
    if t == "Clause":
        return _clause_view(G, n)
    if t == "SourceRecord":
        return _source_view(G, n)
    if t == "Symbol":
        return _symbol_view(G, n)
    if t == "Phrase":
        return _phrase_view(G, n)
    if t == "RiskControl":
        return _risk_view(G, n)
    if t == "LabelVariant":
        return _variant_view(G, n)
    if t == "Approval":
        return _approval_view(G, n, None, None, _ledger_index(sig))
    if t == "Element":
        vid, ver = G.nodes[n].get("variant"), G.nodes[n].get("version")
        b = core.bom(vid, sig) or {}
        bv = (b.get("versions") or {}).get(ver) or {}
        bel = next((e for e in bv.get("elements", []) if e.get("element_id") == G.nodes[n].get("label")), None)
        return _element_view(G, n, bel, _label_art(vid, ver, bv) if bv else None)
    return _generic_view(G, n)


# ----------------------------------------------------------------------------- the neighbourhood
def _resolve(G, sig: str, variant: str | None, element: str | None) -> tuple[str, str, str, str | None]:
    """(variant id, element id, element node, notice) - unknown ids fall back to the default focus with a notice."""
    rows = _variants(sig)
    vids = [r["variant_id"] for r in rows]
    if not vids:
        raise HTTPException(404, {"empty": True, "message": "No compiled labels yet - reset the demo to the baseline."})
    notice = None
    default_vid = DEFAULT_VARIANT if DEFAULT_VARIANT in vids else vids[0]
    vid = variant or default_vid
    if vid not in vids:
        notice = f"Label variant {variant} is not in the portfolio - showing {default_vid}."
        vid = default_vid
    els = graph.elements_of(G, vid)
    if not els:
        raise HTTPException(404, {"empty": True, "message": f"{vid} has no compiled elements in the knowledge graph."})
    by_id = {G.nodes[e]["label"]: e for e in els}
    if element and element in by_id:
        return vid, element, by_id[element], notice
    fallback = DEFAULT_ELEMENT if DEFAULT_ELEMENT in by_id else G.nodes[els[0]]["label"]
    if element:
        notice = f"{element} is not printed on {vid} - showing {fallback}."
    return vid, fallback, by_id[fallback], notice


@functools.lru_cache(maxsize=64)
def _neighbourhood(sig: str, vid: str, el_id: str, el: str, versions: bool) -> dict:
    G = core.kg(sig)
    d = G.nodes[el]
    ver = d["version"]
    b = core.bom(vid, sig) or {}
    bv = (b.get("versions") or {}).get(ver) or {}
    bom_el = next((e for e in bv.get("elements", []) if e.get("element_id") == el_id), None)
    art = _label_art(vid, ver, bv) if bv else None
    recs = _ledger_index(sig)

    nodes: list[dict] = []
    edges: list[dict] = []
    seen: set[str] = set()

    def add(view: dict, group: str, anchor: str | None = None) -> None:
        if view["id"] in seen:
            return
        seen.add(view["id"])
        view.setdefault("dashed", False)
        view["group"] = group
        view["anchor"] = anchor
        view["reach"] = _reach_of(G, view["id"], sig) if view["type"] != "Element" else None
        nodes.append(view)

    def link(a: str, b_: str, typ: str, dashed: bool = False) -> None:
        edges.append({"id": f"{typ}|{a}|{b_}", "source": a, "target": b_, "type": typ, "dashed": dashed})

    add(_element_view(G, el, bom_el, art), "focus")
    for u, _, k in G.in_edges(el, keys=True):
        if k == "REQUIRES":
            add(_clause_view(G, u), "clause")
            link(u, el, "REQUIRES")
    approvals: list[str] = []
    label_node = None
    for _, v, k, data in G.out_edges(el, keys=True, data=True):
        n = G.nodes[v]
        if k == "SOURCED_FROM":
            add(_source_view(G, v), "source")
            link(el, v, "SOURCED_FROM")
        elif k == "RENDERS" and n.get("type") == "Symbol":
            add(_symbol_view(G, v), "render")
            link(el, v, "RENDERS")
            if versions:
                for o, od in G.nodes(data=True):
                    if (od.get("type") == "Symbol" and od.get("symbol") == n.get("symbol") and o != v
                            and od.get("glyph") != n.get("glyph")):
                        add(_symbol_view(G, o, other=True), "version", anchor=v)
                        link(v, o, "OTHER_VERSION", dashed=True)
        elif k == "RENDERS" and n.get("type") == "Phrase":
            add(_phrase_view(G, v, data.get("version")), "render")
            link(el, v, "RENDERS")
        elif k == "MITIGATES":
            add(_risk_view(G, v), "risk")
            link(el, v, "MITIGATES")
        elif k == "APPEARS_ON":
            label_node = v
            lv = _variant_view(G, v, ver)
            lv["meta"]["art"] = art
            lv["meta"]["slot"] = (bom_el or {}).get("printed_in_slot")
            lv["meta"]["bbox_pct"] = _bbox_pct((bom_el or {}).get("slot_bbox_mm"), art)
            add(lv, "label")
            link(el, v, "APPEARS_ON")
            approvals = [w for _, w, k2 in G.out_edges(v, keys=True) if k2 == "APPROVED_BY"]
    approvals = sorted(set(approvals), key=lambda a: G.nodes[a].get("ledger_seq") or 0)
    for a in approvals[-2:]:                      # the latest two e-signatures (RA + QA), like screens/2
        add(_approval_view(G, a, vid, ver, recs), "approval", anchor=label_node)
        link(label_node, a, "APPROVED_BY")

    shown = [a for a in approvals[-2:]]
    signed = [n["meta"]["signed_version"] for n in nodes if n["type"] == "Approval"]
    counts = Counter(n["group"] for n in nodes)
    return {
        "sig": sig, "variant": vid, "version": ver, "element": el_id, "focus": el,
        "nodes": nodes, "edges": edges, "label": art,
        "approvals": {"total": len(approvals), "shown": len(shown),
                      "signed_versions": signed,
                      "current_signed": any(s == ver for s in signed)},
        "counts": {g: counts.get(g, 0) for g in ("clause", "source", "render", "risk", "label", "approval", "version")},
    }


# ----------------------------------------------------------------------------- routes
@router.get("/overview")
def overview() -> dict:
    """Variants to pick from (grouped client-side by SKU), the default focus and whole-graph statistics."""
    sig = core.state_sig()
    G = core.kg(sig)
    rows = _variants(sig)
    variants = [{"variant_id": r["variant_id"], "sku": r["sku"], "market": r["market"], "pack": r["pack"],
                 "pack_name": PACK_NAMES.get(r["pack"], r["pack"]), "size": r.get("size"), "latest": r["latest"],
                 "versions": r.get("versions") or [], "part_no": r.get("part_no"), "elements": r.get("elements"),
                 "printed": r.get("printed"), "traced": r.get("traced"), "verdict": r.get("verdict"),
                 "symbol_pack": r.get("symbol_pack"), "thumb": r.get("png_thumb")} for r in rows]
    ids = [v["variant_id"] for v in variants]
    st = graph.stats(G)
    return {"sig": sig, "variants": variants,
            "default_variant": DEFAULT_VARIANT if DEFAULT_VARIANT in ids else (ids[0] if ids else None),
            "default_element": DEFAULT_ELEMENT,
            "stats": {"nodes": st["nodes"], "edges": st["edges"], "node_types": st["node_types"],
                      "edge_types": st["edge_types"],
                      # Element nodes include whole-label requirements (e.g. language coverage) with no printed slot
                      "printed_elements": sum(1 for _, d in G.nodes(data=True)
                                              if d.get("type") == "Element" and d.get("printed"))},
            "markets": {m: G.nodes.get(f"Market:{m}", {}).get("name", m) for m in C.MARKETS}}


@router.get("/graph")
def neighbourhood(variant: str | None = Query(None, max_length=80), element: str | None = Query(None, max_length=120),
                  versions: bool = Query(True, description="also show the same ISO symbol in the other symbol-pack version")) -> dict:
    """The neighbourhood of one printed element: why it exists, what it renders, where it is printed, who signed."""
    sig = core.state_sig()
    G = core.kg(sig)
    vid, el_id, el, notice = _resolve(G, sig, variant, element)
    res = _neighbourhood(sig, vid, el_id, el, bool(versions))
    return {**res, "notice": notice, "requested": {"variant": variant, "element": element}}


@router.get("/bom")
def label_bom(variant: str = Query(DEFAULT_VARIANT, max_length=80)) -> dict:
    """Label-BOM of the variant's latest version: every element with value, sources, clauses, symbol / phrase
    version, risk controls, approval status, content hash and printed slot, plus the N/A justifications."""
    sig = core.state_sig()
    b = core.bom(variant, sig)
    if not b:
        raise HTTPException(404, {"message": f"No Label-BOM for {variant} - not a compiled label variant."})
    ver = b["latest"]
    bv = b["versions"][ver]
    art = _label_art(variant, ver, bv)
    elements = []
    for i, e in enumerate(bv.get("elements", [])):
        sym = e.get("symbol") or None
        elements.append({
            "index": i, "element_id": e["element_id"], "type": e.get("type"), "value": _text(e.get("value")),
            "rendered": _text(e.get("rendered")), "printed": bool(e.get("printed_in_slot")),
            "slot": e.get("printed_in_slot"), "bbox_mm": e.get("slot_bbox_mm"),
            "bbox_pct": _bbox_pct(e.get("slot_bbox_mm"), art),
            "clauses": [{"id": c.get("id"), "ref": c.get("ref"), "pack": c.get("pack")} for c in e.get("clauses", [])],
            "sources": [{"id": s, **_split_source(s)} for s in e.get("sources", [])],
            "symbol": ({"ref": sym.get("ref"), "glyph": sym.get("glyph"), "glyph_label": _glyph(sym.get("glyph")),
                        "title": sym.get("title"), "pack": sym.get("pack"), "symbol_id": sym.get("symbol_id")}
                       if sym else None),
            "phrases": [{"id": p.get("id"), "lang": p.get("lang"), "version": p.get("version", 1),
                         "status": p.get("status")} for p in _phrase_list(e.get("phrase"))],
            "risk_controls": list(e.get("risk_controls") or []),
            "approval_status": e.get("approval_status"), "content_hash": e.get("content_hash")})
    na = [{"clause": x.get("clause"), "ref": x.get("ref"), "justification": x.get("justification")}
          for x in bv.get("not_applicable_clauses", [])]
    tc = bv.get("trace_coverage") or {}
    facts = {"variant_id": variant, "version": ver,
             "versions": sorted(b["versions"], key=lambda v: int(v[1:]) if v[1:].isdigit() else 0),
             "label_part_no": bv.get("label_part_no"), "sku": bv.get("sku"), "market": bv.get("market"),
             "pack_level": bv.get("pack_level"), "template": bv.get("template"), "symbol_pack": bv.get("symbol_pack"),
             "rule_packs": bv.get("rule_packs") or {}, "spec_sha256": bv.get("spec_sha256"),
             "pdf_sha256": (bv.get("artifacts") or {}).get("pdf_sha256"),
             "trace_coverage": {"printed": tc.get("printed_elements"), "traced": tc.get("traced_to_source_and_requirement")},
             "layout": {"scale": (bv.get("layout") or {}).get("scale"), "min_font_pt": (bv.get("layout") or {}).get("min_font_pt")},
             "master_data": bv.get("master_data") or {}, "label_approval": bv.get("label_approval") or {}}
    return {"sig": sig, "variant_id": variant, "version": ver, "facts": facts, "label": art,
            "elements": elements, "not_applicable": na}


@router.get("/node")
def node(id: str = Query(..., min_length=3, max_length=300)) -> dict:  # noqa: A002 - the graph's node id
    """Any node of the knowledge graph with its attributes and reach across the portfolio."""
    sig = core.state_sig()
    G = core.kg(sig)
    if id not in G:
        raise HTTPException(404, {"message": f"No node {id} in the knowledge graph."})
    v = _view(G, id, sig)
    v.setdefault("dashed", False)
    v["reach"] = _reach_of(G, id, sig)
    v["degree"] = {"in": G.in_degree(id), "out": G.out_degree(id)}
    return v
