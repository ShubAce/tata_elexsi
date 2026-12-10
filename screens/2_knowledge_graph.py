"""Page 2 - Label Knowledge Graph: "why does this element exist?" for any printed element + its Label-BOM.

The neighbourhood is drawn with ``st.graphviz_chart`` (rendered in the browser; no Graphviz binary
needed): rule pack -> clause -REQUIRES-> element -SOURCED_FROM-> master data, -RENDERS-> symbol or
phrase version, -MITIGATES-> risk control, -APPEARS_ON-> label variant -APPROVED_BY-> e-signatures.
"""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from cockpit import data, ui
from labeltwin import graph

# node type -> (fill, border) in the cockpit palette (cockpit/ui.py): the focus element in Teliport gold, clauses in
# cyan, sources in teal, symbols / phrases in violet, risk controls in amber, approvals in green, variants in midnight
FILL = {"Element": ("#FFF4D6", "#D99A00"), "Clause": ("#E8F6FD", "#0A86C2"), "RulePack": ("#F1F4F8", "#94A3B8"),
        "SourceRecord": ("#E6F6F2", "#139E86"), "Symbol": ("#F0ECFC", "#8360DB"), "Phrase": ("#F0ECFC", "#8360DB"),
        "RiskControl": ("#FFF2E0", "#E8820C"), "LabelVariant": ("#FFFFFF", "#0A1B36"),
        "Approval": ("#E7F6EF", "#0F9D6B")}
NL = "\\n"          # DOT line break inside a quoted label


def _split_token(w: str, width: int) -> list[str]:
    """Split an over-long token (file paths, ids) after separators so a node never gets too wide."""
    out, cur = [], ""
    for ch in w:
        cur += ch
        if len(cur) >= width - 6 and ch in "/._#-":
            out.append(cur)
            cur = ""
    return out + ([cur] if cur else [])


def q(text: str, width: int = 26) -> str:
    """DOT-quoted label, word-wrapped at ``width`` characters; ``|`` in ``text`` forces a line break."""
    out = []
    for para in str(text).split("|"):
        line = ""
        for word in para.split(" "):
            parts = _split_token(word, width) if len(word) > width else [word]
            for i, part in enumerate(parts):
                glue = "" if (i > 0 or not line) else " "
                if line and len(line) + len(glue) + len(part) > width:
                    out.append(line)
                    line = part
                else:
                    line = line + glue + part
        out.append(line)
    return '"' + NL.join(x.replace('"', "'") for x in out) + '"'


def trunc(text: str, n: int) -> str:
    """Shorten at a word boundary with an ellipsis."""
    text = str(text)
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0].rstrip(" ,;/-") + " …"


def parse_source(sid: str) -> tuple[str, str, str, str]:
    """'MDM:organisations.yaml#REC/field' -> (system, file, record, field)."""
    system, rest = sid.split(":", 1)
    file, _, rf = rest.partition("#")
    record, _, fld = rf.partition("/")
    return system, file, record, fld


def node(nid: str, typ: str, label: str, bold: bool = False, dashed: bool = False) -> str:
    fill, border = FILL.get(typ, ("#FFFFFF", "#94A3B8"))
    style = "rounded,filled" + (",dashed" if dashed else "")
    return (f'"{nid}" [label={q(label)}, fillcolor="{fill}", color="{border}", style="{style}"'
            + (", penwidth=2.2" if bold else "") + "];")


def edge(a: str, b: str, label: str, back: bool = False, dashed: bool = False) -> str:
    attrs = [f'label=" {label}"'] + (["dir=back"] if back else []) + (["style=dashed"] if dashed else [])
    return f'"{a}" -> "{b}" [{", ".join(attrs)}];'


def neighbourhood_dot(G, el: str, show_versions: bool) -> str:
    """Compact element-centred neighbourhood as DOT, left to right: requiring clauses (with their rule pack) ->
    ELEMENT -> sources / rendered symbol or phrase / label variant -> e-signatures. Two-line labels and few
    nodes per rank keep the type legible when the graph is scaled to the column width."""
    d = G.nodes[el]
    lines = ['digraph KG { rankdir=LR; bgcolor="transparent"; nodesep=0.10; ranksep=0.30; pad=0.03;',
             'node [shape=box, fontname="Segoe UI", fontsize=15, fontcolor="#0E1A2E", margin="0.10,0.04", penwidth=1.2];',
             'edge [fontname="Segoe UI", fontsize=11, color="#94A3B8", fontcolor="#5A6A82", arrowsize=0.7];']
    val = str(d.get("rendered") or d.get("value") or "")
    lines.append(node(el, "Element", f"{d['label']}|{trunc(val, 26)}", bold=True))
    reqs = [u for u, _, k in G.in_edges(el, keys=True) if k == "REQUIRES"]
    for u in reqs[:3]:
        c = G.nodes[u]
        pack = next((G.nodes[pk]["label"] for _, pk, k2 in G.out_edges(u, keys=True) if k2 == "PART_OF"), "")
        lines.append(node(u, "Clause", f"{c['ref']}|{pack}"))
        lines.append(edge(u, el, "REQUIRES"))
    if len(reqs) > 3:
        lines.append(node("more-clauses", "Clause", f"+ {len(reqs) - 3} more|clauses"))
        lines.append(edge("more-clauses", el, "REQUIRES"))
    srcs = [v for _, v, k in G.out_edges(el, keys=True) if k == "SOURCED_FROM"]
    for v in srcs[:2]:
        n = G.nodes[v]
        lines.append(node(v, "SourceRecord", f"{n['system']} {n['file']}|{n['field']}"))
        lines.append(edge(el, v, "SOURCED_FROM"))
    if len(srcs) > 2:
        lines.append(node("more-sources", "SourceRecord", f"+ {len(srcs) - 2} more|source fields"))
        lines.append(edge(el, "more-sources", "SOURCED_FROM"))
    for _, v, k in G.out_edges(el, keys=True):
        n = G.nodes[v]
        if k == "RENDERS" and n["type"] == "Symbol":
            glyph = n["glyph"].upper().replace("_", " ")
            lines.append(node(v, "Symbol", f"ISO 15223-1 {n['symbol']} {glyph}|{n['pack']}"))
            lines.append(edge(el, v, "RENDERS"))
            if show_versions:
                for o, od in G.nodes(data=True):
                    if od.get("type") == "Symbol" and od.get("symbol") == n["symbol"] and o != v and od["glyph"] != n["glyph"]:
                        lines.append(node(o, "Symbol", f"other version {od['glyph'].upper().replace('_', ' ')}|"
                                                       f"{od['pack']}", dashed=True))
                        lines.append(f'"{v}" -> "{o}" [style=dashed, arrowhead=none];')
        elif k == "RENDERS" and n["type"] == "Phrase":
            lines.append(node(v, "Phrase", f"{n['phrase']} [{n['lang']}] v{n.get('version', 1)}|{trunc(n['text'], 26)}"))
            lines.append(edge(el, v, "RENDERS"))
        elif k == "MITIGATES":
            lines.append(node(v, "RiskControl", f"risk control {n['label']}|{trunc(n['hazard'], 26)}"))
            lines.append(edge(el, v, "MITIGATES"))
        elif k == "APPEARS_ON":
            lines.append(node(v, "LabelVariant", f"{n['label']} {d['version']}|{n.get('label_part_no', '')}"))
            lines.append(edge(el, v, "APPEARS_ON"))
            apps = [(w, G.nodes[w]) for _, w, k2 in G.out_edges(v, keys=True) if k2 == "APPROVED_BY"]
            for w, a in sorted(apps, key=lambda x: x[1].get("ledger_seq", 0))[-2:]:
                role = "RA" if "Regulatory" in a["label"] else "QA" if "Quality" in a["label"] else a["label"]
                lines.append(node(w, "Approval", f"e-signature {role}|ledger #{a.get('ledger_seq')}"))
                lines.append(edge(v, w, "APPROVED_BY"))
    lines.append("}")
    return "\n".join(lines)


ui.banner("Label Knowledge Graph", "Why does this element exist? Every printed element links to the clause that "
          "requires it, the master data it comes from, the symbol or phrase version it renders and its approvals.")
sig = data.state_sig()
G = data.kg(sig)
rows = data.portfolio(sig)
vids = [r["variant_id"] for r in rows if r["latest"]]
if not vids:
    ui.note("No compiled labels yet - reset the demo baseline from the sidebar.", "warn")
    st.stop()

c1, c2, c3 = st.columns([3, 3, 2], gap="medium")
vid = c1.selectbox("Label variant", vids, index=vids.index("MTC-PB-3015_EU_BOX") if "MTC-PB-3015_EU_BOX" in vids else 0)
els = graph.elements_of(G, vid)
labels = [G.nodes[e]["label"] for e in els]
el = c2.selectbox("Printed element", els, index=labels.index("authorised_rep") if "authorised_rep" in labels else 0,
                  format_func=lambda e: G.nodes[e]["label"])
show_versions = c3.toggle("Show other symbol versions", value=True,
                          help="Dashed: the same ISO 15223-1 symbol in the other symbol-pack version of the library")

w = graph.why(G, el)
nd = G.nodes[el]
ui.section("Graph neighbourhood", f"{vid} · {nd['version']} · requiring clauses → element → sources, rendered symbol / "
           "phrase, label → e-signatures")
st.graphviz_chart(neighbourhood_dot(G, el, show_versions), use_container_width=True)
st_ = graph.stats(G)
et = st_["edge_types"]
ui.show('<div class="lt-muted">Whole graph: ' + " · ".join(f"{k} {v:,}" for k, v in st_["node_types"].items()) +
        f" - {st_['edges']:,} edges (REQUIRES {et.get('REQUIRES', 0):,}, SOURCED_FROM {et.get('SOURCED_FROM', 0):,}, "
        f"RENDERS {et.get('RENDERS', 0):,}, APPROVED_BY {et.get('APPROVED_BY', 0):,})</div>")
req = "".join(ui.row(c["ref"], [c["title"], c["pack"]], ui.pill("requires", "info")) for c in w["clauses"]) or \
    '<div class="lt-muted">no clause (informative element)</div>'
src = "".join(ui.row(parse_source(s["id"])[3] or s["id"], [" · ".join(parse_source(s["id"])[:3])]
                     + ([f"value: {s['value']}"] if s.get("value") else []), ui.pill("source", "pass"))
              for s in w["sources"]) or '<div class="lt-muted">-</div>'
rend = []
for r in w["renders"]:
    n = G.nodes[r["id"]]
    if n["type"] == "Symbol":
        rend.append(ui.row(f"ISO 15223-1 {n['symbol']} · {n['glyph'].upper().replace('_', ' ')}",
                           [n["title"], f"symbol pack {n['pack']}"], ui.pill("symbol", "navy")))
    else:
        rend.append(ui.row(f"{n['phrase']} [{n['lang']}] v{n.get('version', 1)}", [ui.trunc(n["text"], 90), n.get("status", "")],
                           ui.pill("phrase", "navy")))
rcs = "".join(ui.row(r["id"], [r["hazard"], r["control"]], ui.pill("risk control", "warn")) for r in w["risk_controls"])
apps = []
for a in sorted(w["approvals"], key=lambda x: int(x["id"].split(":")[1]))[-2:]:
    ch = next((G.nodes[c]["label"] for _, c, k in G.out_edges(a["id"], keys=True) if k == "FOR_CHANGE"), "")
    apps.append(ui.row(a["label"], [f"{a['meaning']} · {ch}", (a.get("ts") or "").replace("T", " ").replace("Z", " UTC")],
                       ui.pill("e-signed", "pass")))
val = nd.get("rendered") or nd.get("value")
left, right = st.columns(2, gap="medium")
with left:
    ui.section("Why does this element exist?", "required by a clause, sourced from master data")
    ui.show(ui.card(
        ui.kv([("Element", nd["label"] if nd["label"] == nd["element_type"] else f"{nd['label']} ({nd['element_type']})"),
               ("Printed value", ui.trunc(val, 160)),
               ("Approval status", nd.get("approval_status", "")), ("Content hash", nd.get("content_hash", "")[:16] + "…")])
        + '<h4 style="margin-top:.7rem">Required by</h4>' + req
        + '<h4 style="margin-top:.6rem">Sourced from</h4>' + src))
with right:
    ui.section("Renders and releases", "symbol / phrase version, risk control, e-signatures")
    ui.show(ui.card(
        ('<h4>Renders</h4>' + "".join(rend) if rend else '<h4>Renders</h4><div class="lt-muted">text from master data</div>')
        + ('<h4 style="margin-top:.6rem">Mitigates</h4>' + rcs if rcs else "")
        + '<h4 style="margin-top:.6rem">Released with (latest e-signatures)</h4>'
        + ("".join(apps) or '<div class="lt-muted">not yet approved</div>')))

ui.section("Label-BOM", "every element of the label version with value, source, clauses, symbol / phrase version, "
           "approval status and content hash")
b = data.bom(vid, sig)
ver = b["latest"]
bv = b["versions"][ver]
tab1, tab2 = st.tabs([f"Elements ({len(bv['elements'])})", f"Not-applicable clauses ({len(bv['not_applicable_clauses'])})"])


def _ph(p) -> str:
    ps = p if isinstance(p, list) else [p] if p else []
    return ", ".join(f"{x['id']}/{x['lang']} v{x.get('version', 1)}" for x in ps)


with tab1:
    df = pd.DataFrame([{
        "Element": e["element_id"],
        "Printed": e["rendered"] if isinstance(e["rendered"], str) else json.dumps(e["rendered"], ensure_ascii=False),
        "Required by": ", ".join(c["ref"] for c in e["clauses"]),
        "Source record": ", ".join(s.split("#", 1)[-1] for s in e["sources"]),
        "Symbol": f"{e['symbol']['ref']} ({e['symbol']['pack']})" if e.get("symbol") and e["symbol"].get("ref") else "",
        "Phrase": _ph(e.get("phrase")), "Risk control": ", ".join(e.get("risk_controls", [])),
        "Approval status": e["approval_status"], "Content hash": e["content_hash"][:12]} for e in bv["elements"]])
    ui.show(ui.table(df.to_dict("records"), max_height=380,
                     widths={"Element": "12%", "Printed": "17%", "Required by": "13%", "Source record": "13%",
                             "Symbol": "10%", "Phrase": "10%", "Risk control": "6%", "Approval status": "12%",
                             "Content hash": "7%"}))
with tab2:
    na = [{"Clause": x["ref"], "Written justification": x["justification"]} for x in bv["not_applicable_clauses"]]
    if not na:
        st.write("All clauses of the active rule packs apply to this variant.")
    else:
        ui.show(ui.table(na, widths={"Clause": "18%", "Written justification": "82%"}))
ui.show(f'<div class="lt-muted">Label-BOM {ver}: template {bv["template"]}, symbol pack {bv["symbol_pack"]}, rule packs '
        f'{", ".join(f"{k} {v}" for k, v in bv["rule_packs"].items())}, spec sha256 {bv["spec_sha256"][:16]}... · '
        f'trace coverage {bv["trace_coverage"]["traced_to_source_and_requirement"]}/{bv["trace_coverage"]["printed_elements"]}'
        '</div>')
ui.footer()
