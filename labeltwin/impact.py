"""Impact agent - change request -> affected variants, elements, markets, languages and actions.

Impact is a traversal of the Label Knowledge Graph (no guessing): a symbol-version change follows
``Element -RENDERS-> Symbol``, a master-data change follows ``Element -SOURCED_FROM-> SourceRecord``,
a phrase change follows ``Element -RENDERS-> Phrase`` and a rule change follows
``Clause -REQUIRES-> Element``. The result lists the required regulatory/operational actions:
recompile (artwork) or variable-data regeneration, blind re-verification, translation and linguist
approval, RA/QA re-approval, UDI database update (only if the UDI-DI changes), reprint and the
obsolete label stock from the ERP inventory (scrap or use-up per the change order).

Change request (``cr``) shape::

    {"change_id": "C1", "change_order": "CO-0001", "type": "symbol_version_change", "title": "...",
     "detail": {...}}    # type-specific, see DETAIL_KEYS
"""
from __future__ import annotations

import re
import time
from collections import Counter

from . import config as C
from . import graph, masterdata
from .textfmt import fmt_counts, fmt_list

TYPES = ("symbol_version_change", "master_data_change", "phrase_change", "rule_change")
DETAIL_KEYS = {"symbol_version_change": ("market", "symbol", "from_pack", "to_pack"),
               "master_data_change": ("system", "field", "skus", "from", "to"),
               "phrase_change": ("phrase_id", "to_version"),
               "rule_change": ("pack", "clause")}
# How an ERP field reaches the label. GS1: a change of net quantity needs a new GTIN (new UDI-DI).
FIELD_CLASS = {"shelf_life_months": {"variable"}, "lot": {"variable"}, "mfg_date": {"variable"},
               "expiry_date": {"variable"}, "gtin_unit": {"udi_di"}, "gtin_box": {"udi_di"},
               "gtin_shipper": {"udi_di"}, "units_per_box": {"static", "udi_di"},
               "boxes_per_shipper": {"static", "udi_di"}}


def _graph(G=None):
    if G is not None:
        return G
    try:
        return graph.load()
    except (OSError, ValueError):
        return graph.build()


def _element_summary(G, elements: list[str]) -> dict[str, int]:
    return dict(sorted(Counter(G.nodes[e]["element_type"] for e in elements).items()))


def _stock(md, variants: list[str]) -> dict:
    rows = [md.label_stock[v] for v in variants if v in md.label_stock]
    qty = sum(int(r["on_hand_qty"]) for r in rows)
    value = sum(int(r["on_hand_qty"]) * float(r["unit_cost_usd"]) for r in rows)
    return {"variants_with_stock": len(rows), "labels_on_hand": qty, "value_usd": round(value, 2),
            "source": "ERP:erp_label_stock.csv (pre-printed label stock)"}


def _action(aid: str, title: str, required: bool, detail: str, owner: str) -> dict:
    return {"id": aid, "title": title, "required": required, "detail": detail, "owner": owner}


def assess(cr: dict, G=None, md=None) -> dict:
    """Impact of one change request (see module docstring)."""
    t0 = time.perf_counter()
    G = _graph(G)
    md = md or masterdata.load()
    typ, d = cr["type"], cr.get("detail", {})
    if typ not in TYPES:
        raise ValueError(f"unknown change type '{typ}'")
    missing = [k for k in DETAIL_KEYS[typ] if k not in d]
    if missing:
        raise ValueError(f"{typ} needs {missing}")
    langs: list[str] = []
    field_class: set[str] = {"static"}
    if typ == "symbol_version_change":
        res = graph.impacted_by_symbol(G, d["symbol"], d.get("market"))
        query = (f"Element -RENDERS-> Symbol ISO 15223-1 {d['symbol']} (any pack version)"
                 + (f", market {d['market']}" if d.get("market") else ""))
    elif typ == "master_data_change":
        res = graph.impacted_by_source(G, d["field"], d.get("system", "ERP"))
        if d["skus"] != "ALL":
            keep = set(d["skus"])
            els = [e for e in res["elements"] if C.split_variant(G.nodes[e]["variant"])[0] in keep]
            res = graph._impact(G, set(els))
        field_class = FIELD_CLASS.get(d["field"], {"static"})
        query = f"Element -SOURCED_FROM-> SourceRecord {d.get('system', 'ERP')} field '{d['field']}'"
    elif typ == "phrase_change":
        res = graph.impacted_by_phrase(G, d["phrase_id"])
        langs = res.get("languages", [])
        if d.get("languages"):
            langs = [lg for lg in langs if lg in d["languages"]]
        query = f"Element -RENDERS-> Phrase {d['phrase_id']} (all languages)"
    else:
        res = graph.impacted_by_clause(G, d["clause"])
        query = f"Clause {d['clause']} -REQUIRES-> Element"
        if not res["variants"]:          # check-type clause: applies to every label of its markets
            mk = {m for m, md_m in md.markets.items() if d["pack"] in md_m["rule_packs"]}
            res = {"elements": [], "variants": [v for v in md.variants() if C.split_variant(v)[1] in mk]}
            res.update(variant_count=len(res["variants"]),
                       by_market=dict(Counter(C.split_variant(v)[1] for v in res["variants"])))
            query += " (check clause: every label in its markets is re-verified)"
    variants = res["variants"]
    by_pack = dict(sorted(Counter(C.split_variant(v)[2] for v in variants).items()))
    artwork = typ in ("symbol_version_change", "phrase_change") or (typ == "master_data_change"
                                                                     and "static" in field_class)
    variable_only = typ == "master_data_change" and field_class == {"variable"}
    udi_di = typ == "master_data_change" and "udi_di" in field_class
    rule_only = typ == "rule_change"
    co = cr.get("change_order")
    actions = []
    if artwork:
        actions.append(_action("recompile", "Recompile affected labels as new label versions", True,
                               f"{_pl(len(variants), 'variant')}: constraint-based layout re-run, new PDF/PNG + Label-BOM",
                               "Design agent (compiler)"))
    elif variable_only:
        eff = d.get("effective_from_mfg_date")
        actions.append(_action("regenerate_variable_data", "No artwork recompile — regenerate variable data", True,
                               "use-by date and GS1 AI (17) recomputed at print time" +
                               (f" for lots manufactured on or after {eff}" if eff else "") +
                               "; template and static content unchanged", "ERP / print server"))
    actions.append(_action("reverify", "Blind re-verification by the Verify agent", True,
                           f"all {len(variants)} affected {'variant' if len(variants) == 1 else 'variants'} against the "
                           "active rule packs", "Verify agent"))
    if typ == "phrase_change":
        tr = [lg for lg in langs if lg != "en"]
        actions.append(_action("translation", "Translation + linguist approval", bool(tr),
                               f"changed phrase in {', '.join(tr) or 'no other language'}; Translation QA "
                               "(termbase, placeholders, number formats, overflow) before approval", "Translate agent + linguist"))
    if artwork:
        actions.append(_action("approval", "RA + QA re-approval (e-signature) of each new label version", True,
                               "simulated e-signatures (not Part 11 compliant) recorded in the hash-chained ledger",
                               "RA / QA"))
    elif variable_only:
        actions.append(_action("approval", "No label re-approval — covered by the approved change order", False,
                               f"{co or 'change order'} approved (design change with evidence); QA releases the first "
                               "lot made under the new data", "QA"))
    else:
        actions.append(_action("approval", "RA review of the rule-pack change", True,
                               "rule pack version bump approved before activation", "RA"))
    actions.append(_action("udi_db", "UDI database update (GUDID / EUDAMED)", udi_di,
                           "new UDI-DI — submit/update GUDID and EUDAMED records before release" if udi_di else
                           "not required — the UDI-DI (GTIN) does not change", "RA / UDI coordinator"))
    stock = _stock(md, variants) if artwork else {"variants_with_stock": 0, "labels_on_hand": 0, "value_usd": 0.0,
                                                   "source": "ERP:erp_label_stock.csv"}
    disposition = (cr.get("disposition") or
                   ("not applicable — variable data is printed in line at packaging" if variable_only else
                    "not applicable — verification only" if rule_only else "scrap or use-up per change order"))
    stock["disposition"] = disposition
    use_up = disposition.lower().startswith("use-up")
    scrap = artwork and disposition.lower().startswith("scrap")
    until = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", disposition)
    stock["status"] = "use-up" if artwork and use_up else "scrap" if scrap else "not affected" if not artwork else "per CO"
    stock["scrap_value_usd"] = stock["value_usd"] if scrap else 0.0
    stock["use_up_until"] = until.group(1) if use_up and until else None
    if not artwork:
        reprint = _action("reprint", "Reprint pre-printed label stock", False, "no reprint — artwork unchanged",
                          "Labeling operations")
    elif use_up:
        reprint = _action("reprint", "Reprint pre-printed label stock", False,
                          f"not required now — no scrap: {stock['labels_on_hand']:,} labels on hand may be used up"
                          + (f" until {stock['use_up_until']}" if stock["use_up_until"] else "")
                          + "; new print runs use the new label version", "Labeling operations")
    elif scrap:
        reprint = _action("reprint", "Scrap and reprint pre-printed label stock", True,
                          f"{stock['labels_on_hand']:,} labels (USD {stock['value_usd']:,.2f}) to scrap — "
                          + re.sub(r"^scrap\s*-\s*", "", disposition),
                          "Labeling operations")
    else:
        reprint = _action("reprint", "Reprint pre-printed label stock", True,
                          f"{stock['labels_on_hand']:,} labels (USD {stock['value_usd']:,.2f}) affected — {disposition}",
                          "Labeling operations")
    actions.append(reprint)
    return {
        "change_id": cr.get("change_id"), "change_order": co, "type": typ, "title": cr.get("title"),
        "graph_query": query, "variants": variants, "variant_count": len(variants),
        "by_market": res.get("by_market", {}), "by_pack_level": by_pack, "languages": langs,
        "elements": res.get("elements", []), "element_count": len(res.get("elements", [])),
        "element_types": _element_summary(G, res.get("elements", [])),
        "artwork_change": artwork, "variable_data_only": variable_only, "udi_di_change": udi_di,
        "actions": actions, "stock": stock, "machine_ms": round((time.perf_counter() - t0) * 1000, 1)}


def _pl(n: int, word: str) -> str:
    """'15 variants', '1 variant' (plain plurals in user-facing text, never 'variant(s)')."""
    return f"{n} {word}" + ("" if n == 1 else "s")


def summary_text(imp: dict) -> str:
    """Human-readable impact summary (CLI / ledger)."""
    lines = [f"{imp['change_id'] or ''} {imp['title'] or imp['type']}".strip(),
             f"  graph query : {imp['graph_query']}",
             f"  affected    : {_pl(imp['variant_count'], 'variant')} — {fmt_counts(imp['by_market'])} — "
             f"{fmt_counts(imp['by_pack_level'])}" + (f", languages {fmt_list(imp['languages'])}" if imp["languages"] else ""),
             f"  elements    : {imp['element_count']} ({fmt_counts(imp['element_types'])})",
             f"  artwork change: {imp['artwork_change']}  variable data only: {imp['variable_data_only']}  "
             f"UDI-DI change: {imp['udi_di_change']}"]
    for a in imp["actions"]:
        lines.append(f"  [{'x' if a['required'] else ' '}] {a['title']} — {a['detail']}")
    lines.append(f"  machine time: {imp['machine_ms']} ms")
    return "\n".join(lines)
