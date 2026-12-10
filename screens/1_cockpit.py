"""Page 1 - Cockpit: headline KPIs, the label portfolio, change status, the six agents and recent audit events."""
from __future__ import annotations

from collections import Counter

import streamlit as st

from cockpit import data, ui, views
from labeltwin import config as C
from labeltwin import graph, state

CHANGE_LABELS = {"C1": ("CO-0001", "Authorised-rep symbol EC REP → EU REP (ISO 15223-1 Amd 1:2025)"),
                 "C2": ("CO-0002", "Shelf life 36 → 60 months for lots made from 2026-12-01"),
                 "C3": ("CO-0003", "RBP warning states the rated burst pressure (CAPA-0007)")}

sig = data.state_sig()
rows = data.portfolio(sig)
ui.banner("Portfolio cockpit", f"Labels are compiled artifacts: {len(rows)} variants built from master data and rule "
          "packs, verified blind, traced element by element, every action in a hash-chained ledger.")
chain = data.chain(sig)
arts = data.artifacts(sig)
ev = data.eval_summary() or {}
gst = graph.stats(data.kg(sig))
recs = data.ledger_records(sig)

built = [r for r in rows if r["latest"]]
verdicts = Counter(r["verdict"] for r in built)
printed, traced = sum(r.get("printed", 0) for r in built), sum(r.get("traced", 0) for r in built)
skus, mks, pks = ({r[k] for r in rows} for k in ("sku", "market", "pack"))
n_pass = verdicts.get("PASS", 0)
cm, cl = ev.get("critical_main", {}), ev.get("clean", {})
ui.tiles([
    {"label": "Label variants", "value": f"{len(rows)}", "sub": f"{len(skus)} SKUs × {len(mks)} markets × {len(pks)} pack levels"},
    {"label": "Latest versions verified", "value": f"{n_pass}<small> / {len(built)} PASS</small>",
     "sub": "blind Verify agent on the artwork (PDF text layer + 300 dpi pixels)",
     "pill": ui.pill("all pass", "pass") if built and n_pass == len(built) else
     ui.pill(f"{len(built) - n_pass} need attention", "fail")},
    {"label": "Printed elements traced", "value": f"{traced:,}<small> / {printed:,}</small>",
     "sub": "each to a source record and a requirement (Label-BOM)"},
    {"label": "Audit ledger", "value": ui.pill("INTACT", "pass") if chain["ok"] else ui.pill("BROKEN", "fail"),
     "sub": f"{chain['count']} hash-chained records, anchored · "
            + (f"{arts['checked']} e-signed label versions = files on disk" if arts["ok"] else
               f"{len(arts['problems'])} e-signed file(s) MODIFIED on disk")},
    {"label": "Label Knowledge Graph", "value": f"{gst['nodes']:,}<small> nodes</small>",
     "sub": f"{gst['edges']:,} edges: clauses, symbols, phrases, sources, approvals"},
    {"label": "Critical-defect recall (synthetic test set)",
     "value": f"&ge; {cm.get('lower_95_one_sided', 0) * 100:.2f}<small> %</small>",
     "sub": f"95 % lower bound, label level · {cm.get('caught', 0):,}/{cm.get('n', 0):,} seeded defects caught · "
            f"{cl.get('false_alarms', 0)}/{cl.get('n_clean', 0)} false alarms", "accent": True},
])

# ----------------------------------------------------------------------------- portfolio matrix
ui.section("Label portfolio", "latest version and blind verification verdict per variant; header = active symbol pack")
act = state.active()
by = {(r["sku"], r["market"], r["pack"]): r for r in rows}
head1 = ('<tr><th rowspan="2" style="text-align:left;padding-left:.7rem">Catalogue number</th>'
         + "".join(f'<th class="mk{" sep" if i else ""}" colspan="3">{m} &middot; '
                   f'{ui.esc(act["symbol_pack"][m].replace("ISO15223-1:", "ISO 15223-1:"))}</th>'
                   for i, m in enumerate(C.MARKETS)) + "</tr>")
head2 = "<tr>" + "".join(f'<th class="{"sep" if (j == 0 and i) else ""}">{p.title()}</th>'
                         for i, _ in enumerate(C.MARKETS) for j, p in enumerate(C.PACK_LEVELS)) + "</tr>"
body = []
for sku in sorted(skus):
    first = by[(sku, "US", "UNIT")]
    cells = [f'<td class="sku"><b>{ui.esc(first["ref"])}</b> <span class="lt-muted">&Oslash; {ui.esc(first["size"])}</span></td>']
    for i, m in enumerate(C.MARKETS):
        for j, p in enumerate(C.PACK_LEVELS):
            r = by[(sku, m, p)]
            if not r["latest"]:
                cell = ui.pill("not built", "neutral")
            else:
                v = r.get("verdict") or "-"
                tone = "warn" if r.get("verdict_note") else ui.verdict_tone(v)
                cell = (f'<span class="lt-cell"><span class="ver">{r["latest"]}</span>'
                        f'{ui.pill({"PASS WITH WARNINGS": "WARN"}.get(v, v), tone)}</span>')
            cells.append(f'<td class="{"sep" if (j == 0 and i) else ""}">{cell}</td>')
    body.append("<tr>" + "".join(cells) + "</tr>")
ui.show(f'<div class="lt-matrixwrap"><table class="lt-matrix"><thead>{head1}{head2}</thead>'
        f'<tbody>{"".join(body)}</tbody></table></div>')

# ----------------------------------------------------------------------------- changes, agents, events
c1, c2, c3 = st.columns(3, gap="medium")
with c1:
    ui.section("Changes", "QMS change orders")
    cos, chg = state.change_orders(), state.changes()
    items = []
    for cid, (co_id, title) in CHANGE_LABELS.items():
        rec, co = chg.get(cid), cos.get(co_id, {})
        if rec:
            done = rec["status"].startswith("approved")
            right = ui.pill("released" if done else "awaiting e-sign", "pass" if done else "info")
            sub = f'{rec["impact"]["variant_count"]} variants · {rec["timing_s"]["total"]} s machine time'
        else:
            right = ui.pill(f"CO {co.get('status', '?').lower()}", "neutral")
            sub = "not implemented in this demo state"
        items.append(ui.row(f"{cid} · {co_id}", [title, sub], right))
    ui.show(ui.card("".join(items)))
with c2:
    ui.section("Six human-gated agents", "ledger events per agent")
    esig = sum(1 for r in recs if r.get("actor", {}).get("type") == "human")
    rows_html = "".join(ui.row(a["agent"], a["role"], f'{a["events"]} event{"" if a["events"] == 1 else "s"}',
                               f'last {a["last"][11:16]} UTC' if a["last"] else "not used yet")
                        for a in data.agent_activity(sig))
    ui.show(ui.card(rows_html + f'<p class="muted" style="margin-top:.35rem">{esig} human e-signature'
                                f'{"" if esig == 1 else "s"} (simulated, not Part 11 compliant): AI proposes, rules '
                                f'verify, humans approve.</p>'))
with c3:
    ui.section("Recent audit events", "newest first · times in UTC")
    lines = "".join(ui.row(f'{rec["event"]} <span class="lt-muted" style="font-weight:400">· {ui.esc(views.actor_text(rec))}</span>',
                           ui.esc(ui.trunc(views.event_summary(rec), 96)), f'#{rec["seq"]}', rec["ts"][11:19] + " UTC",
                           raw=True)
                    for rec in list(reversed(recs[-7:])))
    ui.show(ui.card(lines))

# ----------------------------------------------------------------------------- label preview
ui.section("Label preview", "latest compiled version: vector PDF with a real text layer; PNG rasterised from the same PDF")
vids = [r["variant_id"] for r in built] or [r["variant_id"] for r in rows]
pc1, pc2 = st.columns([7, 4], gap="medium")
with pc2:
    vid = st.selectbox("Variant", vids, index=vids.index("MTC-PB-3015_EU_BOX") if "MTC-PB-3015_EU_BOX" in vids else 0)
    r = next(x for x in rows if x["variant_id"] == vid)
    if r["latest"]:
        ui.show(ui.card(ui.kv([
            ("Label part · version", f'{r["part_no"]} · {r["latest"]} (versions {", ".join(r["versions"])})'),
            ("Template", r["template"]), ("Symbol pack", r["symbol_pack"]),
            ("Rule packs", ", ".join(f"{k} {v}" for k, v in r["rule_packs"].items())),
            ("Verification", f'{r.get("verdict")} · risk {r.get("risk")} · {r.get("evaluated_on")}'),
            ("Layout", f'type scale {r["layout_scale"]:.2f} · min. font {r["min_font"]:.2f} pt'),
            ("Elements", f'{r["elements"]} in Label-BOM · {r["traced"]}/{r["printed"]} printed traced'),
            ("PDF sha256", r["pdf_sha"][:24] + "...")])))
with pc1:
    if r["latest"]:
        st.image(data.image_bytes(r["png"], width=1400), use_column_width=True)
ui.footer()
