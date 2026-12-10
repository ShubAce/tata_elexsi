"""Page 3 - Reg-Watch & Impact: notice -> validated rule delta (provider shown) -> impact per market (graph
traversal) -> RA e-signs the change order -> recompile + blind verify -> redline gallery -> RA + QA e-sign
and release -> ledger. Every step calls the real engine; state lives under out/ (reset from the sidebar)."""
from __future__ import annotations

import streamlit as st

from cockpit import data, jobs, ui, views
from cockpit.ui import ORANGE
from labeltwin import changes, impact, regwatch, state

ui.banner("Reg-Watch & Impact", "A regulatory notice becomes a validated rule delta; the Knowledge Graph finds every "
          "affected label; LabelTwin recompiles, verifies and redlines them - and humans approve.")
sig = data.state_sig()
notices = data.notices_now()
by_id = {n["id"]: n for n in notices}


def short(n: dict) -> str:
    return n["id"] + " · " + (n.get("title") or n["file"][len(n["id"]) + 1:-3].replace("_", " "))


nid = st.radio("Regulatory notice", list(by_id), format_func=lambda i: short(by_id[i]), horizontal=True, key="rw_notice")
n = by_id[nid]
delta_path = regwatch.OUT_DIR / f"{nid}_delta.json"
res = data._json(str(delta_path), data.file_sig(delta_path)) if delta_path.exists() else None
target = (res or {}).get("target")
co = state.change_orders()["CO-0001"]
c1 = state.changes().get("C1")
co_ok = co.get("status") == "APPROVED"
released = bool(c1 and c1["status"].startswith("approved"))

# ----------------------------------------------------------------------------- stepper
if nid == "RW-001" or target:
    s = ["done" if res else "now", "done" if res else "todo", "done" if co_ok else ("now" if res else "todo"),
         "done" if c1 else ("now" if co_ok else "todo"), "done" if c1 else "todo",
         "done" if released else ("now" if c1 else "todo")]
    ui.steps(list(zip(["Notice → rule delta (Reg-Watch)", "Impact on 45 labels (graph)", "RA e-signs CO-0001",
                       "Recompile + blind verify", "Automatic redline", "RA + QA e-sign, release"], s)))

# ----------------------------------------------------------------------------- notice + delta
left, right = st.columns([5, 7], gap="medium")
with left:
    ui.section("Regulatory notice", f"{n.get('source', '')} · published {n.get('published', '')}")
    ui.show(ui.card(f'<p><b>{ui.esc(n.get("instrument", ""))}</b></p><div class="lt-quote">{ui.esc(n["body"])}</div>'
                    f'<p class="muted" style="margin-top:.45rem">{ui.esc(n.get("note", ""))}</p>'))
    prov = data.provider()
    if st.button(("Re-analyse" if res else "Analyse notice") + f" with Reg-Watch agent · {data.PROVIDER_LABELS[prov]}",
                 type="secondary" if res else "primary", use_container_width=True, key="rw_analyse"):
        with st.status(f"Reg-Watch agent is reading {nid} ...", expanded=True) as box:
            st.write(f"Language model: {data.PROVIDER_LABELS[prov]} - answer must match the delta JSON schema, "
                     "then pass grounding and consistency rules (else deterministic rules are used).")
            out = regwatch.process(nid, provider=prov)
            box.update(label=f"Rule delta ready in {out['machine_s']} s (provider: {out['llm']['provider']})",
                       state="complete")
        st.rerun()

with right:
    ui.section("Structured rule delta", "LLM summary, schema-validated and rule-checked")
    if not res:
        ui.show(ui.card('<p>No delta yet. Click <b>Analyse notice</b>: the Reg-Watch agent turns the notice into a '
                        'structured delta (change type, symbols, glyph change, dates, actions). The new symbol-pack '
                        'version is then resolved from the versioned symbol library - never taken from the LLM.</p>'))
    else:
        d = res["delta"]
        g = d.get("glyph_change")
        impact_pill = ui.pill("label-content impact", "orange") if d["label_content_impact"] else \
            ui.pill("no label-content impact", "neutral")
        body = (f'<div style="display:flex;gap:.4rem;flex-wrap:wrap;margin-bottom:.45rem">{ui.pill(d["change_type"], "navy")}'
                f'{impact_pill}{ui.pill("confidence " + d["confidence"], "neutral")}</div>'
                f'<div class="lt-quote" style="border-left-color:#F4A90C">{ui.esc(d["summary"])}</div>'
                + ui.kv([("Jurisdictions", ", ".join(d["jurisdictions"])),
                         ("Affected symbols", ", ".join(f"ISO 15223-1 {x}" for x in d["affected_symbols"]) or "-"),
                         ("Glyph change", f'{g["from"]}  →  {g["to"]}' if g else "-"),
                         ("Effective", d.get("effective_date") or "-"),
                         ("Old form acceptable until (last day)", d.get("transition_end") or "-"),
                         ("Proposed actions", "; ".join(x.strip().rstrip(".") for x in d["proposed_actions"]))])
                + f'<div style="margin-top:.55rem;display:flex;gap:.35rem;flex-wrap:wrap">{data.provenance_pills(res["llm"])}</div>')
        if res["llm"].get("fallback_reason"):
            body += f'<p class="muted" style="margin-top:.3rem">Fallback reason: {ui.esc(res["llm"]["fallback_reason"][:220])}</p>'
        rc = res.get("rule_check")
        if rc:              # deterministic cross-check of the delta's date with the rule packs citing the instrument
            body += (f'<div style="margin-top:.5rem">{ui.pill("rule packs agree" if rc["consistent"] else "rule-pack update needed", "pass" if rc["consistent"] else "warn")} '
                     f'<span class="muted">{ui.esc(rc["summary"])}</span></div>')
        prop_tone = "orange" if target and not target.get("already_active") else "neutral"
        body += (f'<div style="margin-top:.55rem">{ui.pill("Proposal", prop_tone)} <b>{ui.esc(res["proposal"])}</b></div>')
        if target:
            body += (f'<p class="muted" style="margin-top:.3rem">Target resolved from the symbol library: '
                     f'{ui.esc(target["from_pack"])} → {ui.esc(target["to_pack"])} ({ui.esc(target.get("transition_note") or "")})</p>')
        ui.show(ui.card(body))

if not res or not target:
    if res and not target:
        ui.note("No label-content impact: the delta is recorded in the audit ledger and no change request is created. "
                + ("RW-003 maps to existing Verify reports + e-signatures (inspection records)." if nid == "RW-003" else "")
                + ("The corrected date is checked against the rule packs that cite the decision (see the rule-pack "
                   "pill above)." if (res or {}).get("rule_check") else ""), "info")
    ui.footer()
    st.stop()

# ----------------------------------------------------------------------------- impact
cr = changes.change_request_for("C1")
imp = impact.assess(cr, G=data.kg(sig))
rows = data.portfolio(sig)
total = len(rows)
per_mk = {m: sum(1 for r in rows if r["market"] == m) for m in ("US", "EU", "JP")}
per_pk = {p: sum(1 for r in rows if r["pack"] == p) for p in ("UNIT", "BOX", "SHIPPER")}
stock = imp["stock"]
ui.section("Impact - Knowledge Graph traversal", f"{imp['graph_query']} · {imp['machine_ms']} ms")
ui.tiles([
    {"label": "Affected label variants", "value": f"{imp['variant_count']}<small> of {total}</small>",
     "sub": f"every label with an element that renders ISO 15223-1 {cr['detail']['symbol']}", "accent": True},
    {"label": "Markets", "value": " · ".join(m for m, c in imp["by_market"].items() if c) + "<small> only</small>",
     "sub": " · ".join(f"{m} {imp['by_market'].get(m, 0)}" for m in per_mk)},
    {"label": "Elements to change", "value": f"{imp['element_count']}",
     "sub": ", ".join(f"{k} × {v}" for k, v in imp["element_types"].items())},
    {"label": "Pre-printed label stock", "value": f"{stock['labels_on_hand']:,}<small> labels</small>",
     "sub": (f"use-up permitted until {stock['use_up_until']} - no scrap (value on hand USD {stock['value_usd']:,.2f})"
             if stock.get("status") == "use-up" else
             f"USD {stock['value_usd']:,.2f} to scrap - {stock['disposition']}" if stock.get("status") == "scrap"
             else f"USD {stock['value_usd']:,.2f} · {stock['disposition']}")},
])
mcol, acol = st.columns([5, 7], gap="medium")
with mcol:
    meters = ui.meter_list([(m, imp["by_market"].get(m, 0), per_mk[m], ORANGE) for m in per_mk])
    meters += '<div style="height:.4rem"></div>' + ui.meter_list(
        [(p.title(), imp["by_pack_level"].get(p, 0), per_pk[p], ui.SERIES[0]) for p in per_pk])
    ui.show(ui.card(meters, title="Affected variants per market and pack level"))
with acol:
    acts = "".join(ui.row(a["title"], [a["detail"]], ui.pill("required" if a["required"] else "not required",
                                                             "orange" if a["required"] else "neutral"), a["owner"])
                   for a in imp["actions"])
    ui.show(ui.card(acts, title="Required actions (Impact agent)"))

# ----------------------------------------------------------------------------- human gates
ui.section("Human gates", "AI proposes, rules verify, humans approve - each decision is an e-signature in the ledger")
g1, g2, g3 = st.columns(3, gap="medium")
with g1:
    if st.button("1 · Approve CO-0001 (RA e-signature)", type="primary" if not co_ok else "secondary",
                 disabled=co_ok, use_container_width=True, key="rw_approve_co"):
        regwatch.approve(nid)
        st.rerun()
    when = (co.get("approved_at_utc") or co.get("approved_on", "")).replace("T", " ").replace("Z", " UTC")
    ui.show(f'<div class="lt-muted">{"CO-0001 APPROVED by " + ui.esc(co.get("approved_by", "")) + " on " + ui.esc(when) if co_ok else "RA reviews the delta and the impact, then e-signs the change order."}</div>')
with g2:
    go = st.button(f"2 · Recompile & verify {imp['variant_count']} labels", type="primary" if co_ok and not c1 else "secondary",
                   disabled=not co_ok or bool(c1), use_container_width=True, key="rw_implement")
    ui.show(f'<div class="lt-muted">{("Implemented: " + str(c1["result"]["compiled"]) + " new versions in " + str(c1["timing_s"]["total"]) + " s machine time") if c1 else "Design agent recompiles, Verify agent checks blind, redlines are generated."}</div>')
with g3:
    if st.button("3 · Approve & release (RA + QA e-signatures)", type="primary" if c1 and not released else "secondary",
                 disabled=not c1 or released, use_container_width=True, key="rw_release"):
        changes.approve_change("C1")
        st.rerun()
    ui.show(f'<div class="lt-muted">{"Released after RA + QA e-signatures (simulated)." if released else "RA and QA sign the new label versions; the labels are released."}</div>')

if go:
    with st.status(f"Implementing C1 on {imp['variant_count']} labels ...", expanded=True) as box:
        out = jobs.run("implement-regwatch", nid, timeout=600, on_event=views.Progress(box))
        box.update(label=(f"C1 implemented in {out.get('wall_s')} s wall time" if out.get("ok") else
                          f"C1 not implemented: {out.get('refused') or out.get('error')}"),
                   state="complete" if out.get("ok") else "error")
    if out.get("ok"):
        st.rerun()

if not c1:
    ui.footer()
    st.stop()

allrecs = data.ledger_records(sig)
if released:
    sigs = [x for x in allrecs if x["event"] in ("approved", "released") and x["payload"].get("change_id") == "C1"]
    rows_html = "".join(
        ui.row(views.actor_text(x) if x["event"] == "approved" else "Release",
               [(x["actor"].get("signature", {}).get("meaning", "") if x["event"] == "approved" else x["payload"].get("note", ""))
                + f' · {len(x["payload"].get("variants", []))} label versions' + (" with their PDF sha256" if x["event"] == "approved" else "")],
               ui.pill("e-signed" if x["event"] == "approved" else "released", "pass"),
               f'ledger #{x["seq"]} · {x["ts"][11:19]} UTC · {x["hash"][:10]}…') for x in sigs)
    ui.show(ui.card(rows_html, title="Release record — simulated e-signatures (not Part 11 compliant), hash-chained"))

# ----------------------------------------------------------------------------- results
r = c1["result"]
rel = r["released_versions_reverified"]
notes = {e.get("verdict_note") for e in rel.get("examples", [])}
t = c1["timing_s"]
ui.section("Result of change C1", f"{c1['change_order']} · source {c1['source']} · status: {c1['status']}")
ui.tiles([
    {"label": "New label versions", "value": f"{r['compiled']}<small> × " + ", ".join(sorted({v[1] for v in r['versions'].values()})) + "</small>",
     "sub": f"layout scale min {r['min_layout_scale']:.2f} · min font {r['min_font_pt']:.2f} pt"},
    {"label": "Blind verification of new versions", "value": " · ".join(f"{v}<small> {k}</small>" for k, v in r["verdicts"].items()),
     "sub": "verifier sees only the PDF/PNG + master data + active rule packs",
     "pill": ui.pill("all pass", "pass") if set(r["verdicts"]) == {"PASS"} else ui.pill("check results", "fail")},
    {"label": "Released v1 under the new pack", "value": f"{rel['count']}<small> policy deviations</small>",
     "sub": "; ".join(x for x in notes if x) or str(rel["verdicts"])},
    {"label": "Machine time", "value": f"{t['total']}<small> s</small>",
     "sub": f"for {imp['variant_count']} variants, up to {changes._workers(imp['variant_count'], None)} worker processes"},
])
parts = [("compile", t.get("compile", 0)), ("verify new", t.get("verify", 0)), ("re-verify released", t.get("reverify_released", 0)),
         ("redline", t.get("redline", 0))]
other = round(t["total"] - sum(v for _, v in parts), 2)
ui.show(ui.card(ui.seg_bar(parts + [("impact, state, graph", max(other, 0.0))]), title="Machine time per step (seconds)"))

ui.section("Redline gallery", "pixel diff + PDF text diff + barcode data diff + symbol recognition, v1 released vs v2 proposed")
reds = {x["variant_id"]: x for x in r["redlines"]}
vlist = sorted(reds)
rc1, rc2 = st.columns([3, 9], gap="medium")
with rc1:
    pick = st.selectbox("Variant", vlist, index=vlist.index("MTC-PB-3015_EU_BOX") if "MTC-PB-3015_EU_BOX" in vlist else 0)
    lines = "".join(ui.row(v.replace("MTC-PB-", "").replace("_", " · "),
                           ["; ".join(f"{i['before']} → {i['after']}" for i in reds[v]["items"] if i["kind"] == "symbol")
                            or ", ".join(reds[v]["kinds"])],
                           f'{reds[v]["changes"]}', "changes") for v in vlist)
    ui.show(f'<div class="lt-card" style="max-height:470px;overflow:auto;padding:.3rem .8rem">{lines}</div>')
with rc2:
    img = data.image_bytes(reds[pick]["png"], width=1700)
    if img:
        st.image(img, use_column_width=True)

ui.section("Audit trail of this change", "hash-chained ledger records")
seq_of = lambda ev: [x["seq"] for x in allrecs if x["event"] == ev and x["payload"].get("change_id") == "C1"]  # noqa: E731
lo, hi = (seq_of("change_proposed") or [0])[-1], (seq_of("change_implemented") or [-1])[-1]
recs = [x for x in allrecs if lo <= x["seq"] <= hi or x["payload"].get("change_id") == "C1"
        or x["payload"].get("change_order") == "CO-0001" or (x["event"] == "regwatch" and x["payload"].get("notice_id") == nid)]
df = views.ledger_df(recs, group_batches=True)
ui.show(ui.table(df.to_dict("records"), nowrap=("#", "Time (UTC)", "Event", "Hash", "Prev"), max_height=360))
ui.footer()
