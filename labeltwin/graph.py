"""Label Knowledge Graph - a networkx MultiDiGraph over products, markets, rules and label content.

Typed nodes: SKU, Market, PackLevel, LabelVariant, Element, Clause, Symbol (per pack version),
Phrase (per language), SourceRecord, RiskControl, Approval, ChangeOrder (+ RulePack).
Semantic edges: REQUIRES (Clause -> Element), SOURCED_FROM (Element -> SourceRecord),
RENDERS (Element -> Symbol | Phrase), APPEARS_ON (Element -> LabelVariant),
MITIGATES (Element -> RiskControl), APPROVED_BY (LabelVariant -> Approval).
Structural edges: HAS_VARIANT, FOR_MARKET, AT_LEVEL, APPLIES_IN, PART_OF, FOR_CHANGE.

The graph is materialised from master data, the active rule packs and the compiled Label-BOMs
(``out/labels/*/label_bom.json``) plus approvals from the ledger, so every printed element can
answer "why does this element exist?" and change impact is a graph traversal.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import networkx as nx

from . import config as C
from . import ledger, masterdata
from .rules import RuleEngine

SEMANTIC = ("REQUIRES", "SOURCED_FROM", "RENDERS", "APPEARS_ON", "MITIGATES", "APPROVED_BY")


def _n(kind: str, key: str) -> str:
    return f"{kind}:{key}"


def build(md=None, engine: RuleEngine | None = None, versions: str = "latest", with_ledger: bool = True,
          labels_root: Path | None = None) -> nx.MultiDiGraph:
    md = md or masterdata.load()
    engine = engine or RuleEngine(md)
    G = nx.MultiDiGraph(name="LabelTwin Label Knowledge Graph")
    for m, d in md.markets.items():
        G.add_node(_n("Market", m), type="Market", label=m, name=d["name"], languages=d["languages"])
    for p, d in md.pack_levels.items():
        G.add_node(_n("PackLevel", p), type="PackLevel", label=p, name=d["name"], barcode=d["barcode"])
    for sku, rec in md.skus.items():
        G.add_node(_n("SKU", sku), type="SKU", label=sku, ref=rec.ref, size=f"{rec.diameter_mm} x {rec.length_mm} mm",
                   gtins=rec.gtin, lot=rec.lot, shelf_life_months=rec.shelf_life_months)
    for vid in md.variants():
        info = md.variant_info(vid)
        n = _n("LabelVariant", vid)
        G.add_node(n, type="LabelVariant", label=vid, label_part_no=info["label_part_no"],
                   on_hand=int(md.label_stock.get(vid, {}).get("on_hand_qty", 0)))
        G.add_edge(_n("SKU", info["sku"]), n, key="HAS_VARIANT", type="HAS_VARIANT")
        G.add_edge(n, _n("Market", info["market"]), key="FOR_MARKET", type="FOR_MARKET")
        G.add_edge(n, _n("PackLevel", info["pack_level"]), key="AT_LEVEL", type="AT_LEVEL")
    for rp in engine.packs.values():
        pn = _n("RulePack", f"{rp.pack_id}@{rp.version}")
        G.add_node(pn, type="RulePack", label=f"{rp.pack_id}@{rp.version}", title=rp.title, status=rp.status,
                   effective_from=rp.effective_from)
        markets = list(md.markets) if rp.market == "ALL" else [rp.market]
        for cl in rp.clauses:
            cn = _n("Clause", cl.id)
            G.add_node(cn, type="Clause", label=cl.id, ref=cl.ref, title=cl.title, severity=cl.severity,
                       requires=cl.requires, check=cl.check, applies_if=cl.applies_if,
                       na_justification=cl.na_justification, pack=f"{rp.pack_id}@{rp.version}")
            G.add_edge(cn, pn, key="PART_OF", type="PART_OF")
            for m in markets:
                if rp.pack_id in md.markets[m]["rule_packs"]:
                    G.add_edge(cn, _n("Market", m), key="APPLIES_IN", type="APPLIES_IN")
    for pack_name, pack in engine.symbol_packs["packs"].items():
        ids = set(pack.get("symbols", {})) | set(pack.get("overrides", {}))
        if "base" in pack:
            ids |= set(engine.symbol_packs["packs"][pack["base"]]["symbols"])
        from .rules import resolve_symbol
        for sid in sorted(ids):
            d = resolve_symbol(engine.symbol_packs, pack_name, sid)
            G.add_node(_n("Symbol", f"{pack_name}/{sid}"), type="Symbol", label=f"{sid} ({pack_name})",
                       symbol=sid, pack=pack_name, glyph=d["glyph"], title=d["title"], defined_in=d["defined_in"])
    for pid, ph in md.phrases.items():
        for lg, txt in ph["text"].items():
            G.add_node(_n("Phrase", f"{pid}/{lg}"), type="Phrase", label=f"{pid}/{lg}", phrase=pid, lang=lg, text=txt,
                       version=ph.get("version", 1), status=md.phrase_status(pid, lg))
    for rc_id, rc in md.risk_controls.items():
        G.add_node(_n("RiskControl", rc_id), type="RiskControl", label=rc_id, hazard=rc["hazard"], control=rc["control"])
    _add_boms(G, md, versions, labels_root or C.LABELS_OUT)
    if with_ledger:
        _add_ledger(G)
    return G


def _source_node(G, sid: str, md) -> str:
    n = _n("SourceRecord", sid)
    if n not in G:
        system, rest = sid.split(":", 1)
        file, _, rf = rest.partition("#")
        record, _, fld = rf.partition("/")
        value = None
        if system == "ERP" and file == "erp_master.csv" and record in md.skus:
            rec = md.skus[record]
            value = {"lot": rec.lot, "mfg_date": rec.mfg_date.isoformat(), "shelf_life_months": rec.shelf_life_months,
                     "expiry_date": rec.expiry_date.isoformat(), "ref": rec.ref, "gtin_unit": rec.gtin["UNIT"],
                     "gtin_box": rec.gtin["BOX"], "gtin_shipper": rec.gtin["SHIPPER"]}.get(fld)
        G.add_node(n, type="SourceRecord", label=sid, system=system, file=file, record=record, field=fld,
                   value=None if value is None else str(value))
    return n


def _add_boms(G, md, versions: str, root: Path) -> None:
    for vid in md.variants():
        path = Path(root) / vid / "label_bom.json"
        if not path.exists():
            continue
        boms = C.read_json(path)
        keep = [boms["latest"]] if versions == "latest" else sorted(boms["versions"])
        vn = _n("LabelVariant", vid)
        for ver in keep:
            bom = boms["versions"][ver]
            G.nodes[vn].setdefault("versions", []).append(ver)
            G.nodes[vn]["latest"] = boms["latest"]
            G.nodes[vn]["symbol_pack"] = bom["symbol_pack"]
            for el in bom["elements"]:
                en = _n("Element", f"{vid}/{ver}/{el['element_id']}")
                G.add_node(en, type="Element", label=el["element_id"], element_type=el["type"], version=ver,
                           variant=vid, value=json.dumps(el["value"], ensure_ascii=False) if not isinstance(el["value"], str)
                           else el["value"], rendered=el["rendered"], content_hash=el["content_hash"],
                           approval_status=el["approval_status"], printed=bool(el["printed_in_slot"]))
                G.add_edge(en, vn, key="APPEARS_ON", type="APPEARS_ON")
                for cl in el["clauses"]:
                    cn = _n("Clause", cl["id"])
                    if cn not in G:  # e.g. QMS risk-control requirements (pseudo-clauses)
                        G.add_node(cn, type="Clause", label=cl["id"], ref=cl["ref"], title=cl["ref"], pack=cl["pack"],
                                   severity="major", requires=[el["type"]], check=None, applies_if=None,
                                   na_justification=None)
                    G.add_edge(cn, en, key="REQUIRES", type="REQUIRES", ref=cl["ref"])
                for sid in el["sources"]:
                    G.add_edge(en, _source_node(G, sid, md), key="SOURCED_FROM", type="SOURCED_FROM")
                sym = el.get("symbol")
                if sym and sym.get("ref"):
                    G.add_edge(en, _n("Symbol", f"{sym['pack']}/{sym['ref']}"), key="RENDERS", type="RENDERS")
                phs = el.get("phrase")
                for ph in (phs if isinstance(phs, list) else [phs] if phs else []):
                    G.add_edge(en, _n("Phrase", f"{ph['id']}/{ph['lang']}"), key="RENDERS", type="RENDERS",
                               version=ph.get("version"))
                for rc in el.get("risk_controls", []):
                    G.add_edge(en, _n("RiskControl", rc), key="MITIGATES", type="MITIGATES")


def _add_ledger(G) -> None:
    for rec in ledger.read():
        p = rec["payload"]
        if rec["event"] == "change_proposed" and p.get("change_id"):
            G.add_node(_n("ChangeOrder", p["change_id"]), type="ChangeOrder", label=p["change_id"],
                       title=p.get("title", ""), status="proposed", ts=rec["ts"])
        if rec["event"] == "approved":
            an = _n("Approval", f"{rec['seq']}")
            sig = rec["actor"].get("signature", {})
            G.add_node(an, type="Approval", label=f"{sig.get('role', '')} {sig.get('signed_by', '')}".strip(),
                       meaning=sig.get("meaning"), ts=rec["ts"], ledger_seq=rec["seq"], ledger_hash=rec["hash"])
            for vid in p.get("variants", []):
                vn = _n("LabelVariant", vid)
                if vn in G:
                    G.add_edge(vn, an, key="APPROVED_BY", type="APPROVED_BY", version=p.get("version"))
            if p.get("change_id"):
                cn = _n("ChangeOrder", p["change_id"])
                if cn not in G:
                    G.add_node(cn, type="ChangeOrder", label=p["change_id"], status="approved")
                G.add_edge(an, cn, key="FOR_CHANGE", type="FOR_CHANGE")


# ----------------------------------------------------------------------------- queries
def elements_of(G, vid: str, version: str | None = None) -> list[str]:
    vn = _n("LabelVariant", vid)
    out = [u for u, _, k in G.in_edges(vn, keys=True) if k == "APPEARS_ON"]
    return [e for e in out if version is None or G.nodes[e]["version"] == version]


def why(G, element_node: str) -> dict:
    """Answer 'why does this element exist?': clauses, sources, symbol/phrase, risk controls, approvals."""
    d = G.nodes[element_node]
    out = {"element": element_node, "element_type": d["element_type"], "value": d["value"],
           "clauses": [], "sources": [], "renders": [], "risk_controls": [], "variant": d["variant"], "approvals": []}
    for u, _, k in G.in_edges(element_node, keys=True):
        if k == "REQUIRES":
            c = G.nodes[u]
            out["clauses"].append({"id": c["label"], "ref": c["ref"], "title": c["title"], "pack": c["pack"]})
    for _, v, k in G.out_edges(element_node, keys=True):
        nd = G.nodes[v]
        if k == "SOURCED_FROM":
            out["sources"].append({"id": nd["label"], "system": nd["system"], "value": nd.get("value")})
        elif k == "RENDERS":
            out["renders"].append({"id": v, "type": nd["type"], "detail": nd.get("title") or nd.get("text")})
        elif k == "MITIGATES":
            out["risk_controls"].append({"id": nd["label"], "hazard": nd["hazard"], "control": nd["control"]})
        elif k == "APPEARS_ON":
            for _, a, k2 in G.out_edges(v, keys=True):
                if k2 == "APPROVED_BY":
                    out["approvals"].append({"id": a, **{x: G.nodes[a].get(x) for x in ("label", "meaning", "ts")}})
    return out


def neighbourhood(G, node: str, radius: int = 1) -> nx.MultiDiGraph:
    return nx.ego_graph(G.to_undirected(as_view=True), node, radius=radius).copy()


def _impact(G, element_nodes: set[str]) -> dict:
    variants = sorted({G.nodes[e]["variant"] for e in element_nodes})
    by_market = Counter(C.split_variant(v)[1] for v in variants)
    return {"elements": sorted(element_nodes), "variants": variants, "variant_count": len(variants),
            "by_market": dict(sorted(by_market.items()))}


def impacted_by_symbol(G, symbol_ref: str, market: str | None = None) -> dict:
    """Elements rendering ISO 15223-1 symbol ``symbol_ref`` (any pack version)."""
    els = {u for u, v, k in G.edges(keys=True) if k == "RENDERS" and G.nodes[v]["type"] == "Symbol"
           and G.nodes[v]["symbol"] == symbol_ref}
    if market:
        els = {e for e in els if C.split_variant(G.nodes[e]["variant"])[1] == market}
    return _impact(G, els)


def impacted_by_source(G, field: str, system: str = "ERP", record: str | None = None) -> dict:
    els = {u for u, v, k in G.edges(keys=True) if k == "SOURCED_FROM" and G.nodes[v]["system"] == system
           and G.nodes[v]["field"] == field and (record is None or G.nodes[v]["record"] == record)}
    return _impact(G, els)


def impacted_by_phrase(G, phrase_id: str, lang: str | None = None) -> dict:
    els = {u for u, v, k in G.edges(keys=True) if k == "RENDERS" and G.nodes[v]["type"] == "Phrase"
           and G.nodes[v]["phrase"] == phrase_id and (lang is None or G.nodes[v]["lang"] == lang)}
    res = _impact(G, els)
    res["languages"] = sorted({G.nodes[v]["lang"] for e in els for _, v, k in G.out_edges(e, keys=True)
                               if k == "RENDERS" and G.nodes[v]["type"] == "Phrase" and G.nodes[v]["phrase"] == phrase_id})
    return res


def impacted_by_clause(G, clause_id: str) -> dict:
    return _impact(G, {v for u, v, k in G.out_edges(_n("Clause", clause_id), keys=True) if k == "REQUIRES"})


def stats(G) -> dict:
    return {"nodes": G.number_of_nodes(), "edges": G.number_of_edges(),
            "node_types": dict(sorted(Counter(d.get("type", "?") for _, d in G.nodes(data=True)).items())),
            "edge_types": dict(sorted(Counter(k for _, _, k in G.edges(keys=True)).items()))}


def save(G, path: Path | None = None) -> Path:
    path = path or (C.GRAPH_OUT / "label_kg.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    data = nx.node_link_data(G, edges="links")
    C.write_json(path, data)
    return path


def load(path: Path | None = None) -> nx.MultiDiGraph:
    data = C.read_json(path or (C.GRAPH_OUT / "label_kg.json"))
    return nx.node_link_graph(data, directed=True, multigraph=True, edges="links")
