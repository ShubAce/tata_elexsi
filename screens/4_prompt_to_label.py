"""Page 4 - Prompt-to-Label: natural-language change -> schema-validated change request -> decision against the
QMS change-order register -> impact -> implementation (C2); and GenAI drafting of a new warning phrase that
stays PENDING until RA (source) and linguists (translations) approve it."""
from __future__ import annotations

import streamlit as st

from cockpit import data, jobs, ui, views
from labeltwin import authoring, changes, prompt, state
from labeltwin.textfmt import fmt_counts, fmt_num

EXAMPLES = [("No change order", "Extend the shelf life of the PTCA balloon catheter to 60 months"),
            ("Approved CO-0002", "Implement approved change CO-0002: extend shelf life from 36 to 60 months"),
            ("Wrong value", "Implement approved change CO-0002: extend shelf life from 36 to 72 months"),
            ("CO in review", "Implement CO-0004: change the shipper quantity from 10 to 12 boxes")]
PREVIEWS = [("US box", "MTC-PB-3015_US_BOX"), ("JP box", "MTC-PB-3015_JP_BOX"), ("EU box", "MTC-PB-3015_EU_BOX")]
LANG = {"en": "English (source)", "de": "German", "fr": "French", "it": "Italian", "es": "Spanish", "ja": "Japanese"}

ui.banner("Prompt-to-Label", "Plain-language change requests are parsed into schema-validated change requests and "
          "accepted only against an APPROVED change order; GenAI drafts new phrases that stay pending until humans approve.")
sig = data.state_sig()
prov = data.provider()
tab1, tab2 = st.tabs(["Change request from a prompt", "GenAI phrase drafting (Author agent)"])


def decisions(limit: int = 6) -> list[dict]:
    files = sorted(prompt.OUT_DIR.glob("prompt_*.json"), reverse=True)[:limit]
    out = []
    for f in files:
        d = data._json(str(f), data.file_sig(f))
        d["file"] = data.rel(f)
        out.append(d)
    return out


def decision_card(res: dict) -> str:
    ok = res["accepted"]
    p = res["parsed"]
    head = (f'<div style="display:flex;gap:.45rem;align-items:center;flex-wrap:wrap">'
            f'{ui.pill("ACCEPTED" if ok else "REFUSED", "pass" if ok else "fail")}'
            f'<span style="font-style:italic;color:#2B3B55">&ldquo;{ui.esc(res["prompt"])}&rdquo;</span></div>')
    body = f'<p style="margin:.45rem 0 .35rem 0"><b>{ui.esc(res["reason"])}</b></p>'
    scope = ", ".join(p.get("skus") or []) + (" · " if p.get("skus") and p.get("market") else "") +         (f"{p['market']} market" if p.get("market") else "")
    fields = [("Intent", p.get("intent")), ("Change order", p.get("change_order") or "none referenced"),
              ("ERP field", p.get("field") or "-"), ("Scope requested", scope or "not limited (all SKUs, all markets)"),
              ("Values", f'{fmt_num(p.get("from_value")) if p.get("from_value") is not None else "?"} → '
                         f'{fmt_num(p.get("to_value")) if p.get("to_value") is not None else "?"} {p.get("unit") or ""}')]
    return head + body + ui.kv([(k, str(v)) for k, v in fields]) + \
        f'<div style="margin-top:.5rem;display:flex;gap:.35rem;flex-wrap:wrap">{data.provenance_pills(res["llm"])}</div>'


# ============================================================================= tab 1
with tab1:
    if "prompt_text" not in st.session_state:
        st.session_state["prompt_text"] = EXAMPLES[0][1]

    def _use(t: str) -> None:
        st.session_state["prompt_text"] = t

    ui.section("Request", "try the examples - only an approved change order whose scope matches is accepted")
    ec = st.columns(len(EXAMPLES))
    for col, (lab, txt) in zip(ec, EXAMPLES):
        col.button(lab, on_click=_use, args=(txt,), use_container_width=True, key=f"ex_{lab}")
    st.text_area("Change request in plain language", key="prompt_text", height=68, label_visibility="collapsed")
    if st.button(f"Interpret request · {data.PROVIDER_LABELS[prov]}", type="primary", key="prompt_go"):
        with st.status("Author agent is parsing the request ...", expanded=True) as box:
            st.write("LLM output must match the change-request JSON schema; numbers and change-order ids must "
                     "appear in the request (grounding); the decision is made by rules against the QMS register.")
            res = prompt.run(st.session_state["prompt_text"], provider=prov)
            box.update(label=("ACCEPTED - " if res["accepted"] else "REFUSED - ") + res["reason"][:110],
                       state="complete" if res["accepted"] else "error")
        st.session_state["prompt_last"] = res.get("file")
        st.rerun()

    def scope_text(sc: dict) -> str:
        k = sc.get("kind", "")
        if k == "master_data_change":
            return f"ERP {sc.get('field')}: {sc.get('from')} → {sc.get('to')}"
        if k == "symbol_version_change":
            return f"{sc.get('market')} symbol {sc.get('symbol')} → {sc.get('to_pack')}"
        if k == "phrase_change":
            return f"{sc.get('phrase_id')} → v{sc.get('to_version')}"
        return k

    register = "".join(ui.row(f"{co_id} · {scope_text(co.get('scope', {}))}", ui.trunc(co.get("title", ""), 90),
                              ui.pill(co.get("status", "?"), "pass" if co.get("status") == "APPROVED" else "neutral"))
                       for co_id, co in state.change_orders().items())
    log = decisions()
    if not log:
        nl, nr = st.columns([7, 5], gap="medium")
        with nl:
            ui.note("No decision yet in this demo state - pick an example and click Interpret request.", "info")
        with nr:
            ui.section("QMS change-order register", "simulated; only APPROVED orders can be implemented")
            ui.show(ui.card(register))
    else:
        latest = next((d for d in log if d.get("file") == st.session_state.get("prompt_last")), log[0])
        dl, dr = st.columns([7, 5], gap="medium")
        with dl:
            ui.section("Latest decision", latest.get("ts", "").replace("T", " ").replace("Z", " UTC"))
            ui.show(ui.card(decision_card(latest)))
            if latest["accepted"] and latest.get("impact"):
                imp = latest["impact"]
                ui.tiles([{"label": "Affected variants", "value": f"{imp['variant_count']}<small> of {len(data.portfolio(sig))}</small>",
                           "sub": fmt_counts(imp["by_market"])},
                          {"label": "Artwork change", "value": "no" if not imp["artwork_change"] else "yes",
                           "sub": "variable data only (use-by date + GS1 AI 17)" if imp["variable_data_only"] else ""},
                          {"label": "UDI-DI change", "value": "no" if not imp["udi_di_change"] else "yes",
                           "sub": "GTIN unchanged - no GUDID / EUDAMED update" if not imp["udi_di_change"] else "new GTIN"}])
        with dr:
            ui.section("Decision log", "every decision is written to the ledger")
            rows = "".join(ui.row(("ACCEPTED " if d["accepted"] else "REFUSED ") + d.get("ts", "")[11:19] + " UTC",
                                  [f'"{ui.trunc(d["prompt"], 80)}"', ui.trunc(d["reason"], 118)],
                                  ui.pill(d["llm"]["provider"], "navy" if d["llm"]["provider"] != "rules" else "neutral"),
                                  f'{d["llm"]["latency_s"]} s') for d in log)
            ui.show(ui.card(rows))
            ui.section("QMS change-order register", "simulated")
            ui.show(ui.card(register))

        c2 = state.changes().get("C2")
        accepted_c2 = next((d for d in log if d["accepted"] and (d.get("change_request") or {}).get("change_id") == "C2"), None)
        if accepted_c2 and (accepted_c2 is not latest or c2):     # keep the accepted request next to C2
            ui.show(f'<div class="lt-muted" style="margin:.4rem 0 .2rem 0">{ui.pill("ACCEPTED", "pass")} request behind '
                    f'C2: &ldquo;{ui.esc(accepted_c2["prompt"])}&rdquo; · {ui.esc(accepted_c2.get("ts", "")[11:19])} UTC · '
                    f'{ui.esc(accepted_c2["reason"])}</div>')
        if accepted_c2 and not c2:
            if st.button(f"Implement C2: regenerate variable data for {accepted_c2['impact']['variant_count']} variants and verify", type="primary",
                         key="c2_go"):
                with st.status("Implementing C2 (CO-0002) ...", expanded=True) as box:
                    out = jobs.run("implement-prompt", accepted_c2["file"], timeout=900, on_event=views.Progress(box))
                    box.update(label=(f"C2 implemented in {out.get('wall_s')} s" if out.get("ok") else
                                      f"C2 not implemented: {out.get('refused') or out.get('error')}"),
                               state="complete" if out.get("ok") else "error")
                if out.get("ok"):
                    st.rerun()
        if c2 and not c2["status"].startswith("approved"):
            if st.button("Approve & release C2 (RA + QA e-signatures on the print proofs)", key="c2_release"):
                changes.approve_change("C2")
                st.rerun()
        if c2:
            r = c2["result"]
            co2 = state.change_orders()[c2["change_order"]]
            eff = co2["effectivity"]["from"]
            ui.section("Result of change C2", f"{c2['change_order']} · {c2['status']} · machine time {c2['timing_s']['total']} s")
            ui.tiles([{"label": "Artwork versions created", "value": f"{r['artwork_versions_created']}",
                       "sub": f"static content identical for {r['static_content_unchanged']}/{r['proofs']} variants"},
                      {"label": f"New print proofs (lots from {eff})", "value": " · ".join(f"{v}<small> {k}</small>" for k, v in r["verdicts_after"].items()),
                       "sub": f"{r['planned_batches_after_effectivity']} planned ERP batches get 60 months", "pill": ui.pill("blind verified", "pass")},
                      {"label": "Stale 36-month proofs", "value": f"{r['stale_36_month_proofs_blocked']}<small> / {r['proofs']} blocked</small>",
                       "sub": "the verifier rejects a print made with the old rule"},
                      {"label": "Earlier lots", "value": f"{r['pre_effectivity_lots_unchanged']}<small> / {r['proofs']} unchanged</small>",
                       "sub": f"lots made before {eff} keep {co2['scope']['from']} months"}])
            ex = [{"Variant": e["variant_id"].replace("MTC-PB-", ""), "Lot": e["lot"], "Made": e["mfg_date"],
                   f"Use-by: {co2['scope']['from']} → {co2['scope']['to']} months": f'{e["expiry_before"]} → {e["expiry_after"]}'}
                  for e in r["rows"]]
            xl, xr = st.columns([5, 7], gap="medium")
            with xl:
                ui.show(ui.table(ex, nowrap=tuple(ex[0]), max_height=330))
                lcr = prompt.OUT_DIR / "LCR-C2.json"
                if lcr.exists():
                    rec = data._json(str(lcr), data.file_sig(lcr))
                    ui.show(ui.card(ui.kv([("Record", f'{rec["record_id"]} - {rec["status"]}'),
                                           ("Change order", rec["change_order"]),
                                           ("Requested by prompt", rec["requested_by_prompt"]),
                                           ("Parsed by", rec["parsed_by"])]), title="Draft label-change record for RA / QA"))
            with xr:
                red = next((x for x in r["redlines"] if x["variant_id"] == "MTC-PB-3015_US_UNIT"), r["redlines"][0])
                img = data.image_bytes(red["png"], width=1500)
                if img:
                    st.image(img, use_column_width=True)

# ============================================================================= tab 2
with tab2:
    ui.section("Request from risk management", "the Author agent drafts EN + DE/FR/IT/ES/JA; nothing prints before approval")
    req = st.text_input("Request", value="Add a warning not to use the catheter with power injectors.", key="author_req",
                        label_visibility="collapsed")
    if st.button(f"Draft warning with Author agent · {data.PROVIDER_LABELS[prov]}", type="primary", key="author_go"):
        with st.status("Author agent is drafting the warning and five translations ...", expanded=True) as box:
            st.write("Checks before the draft is stored: JSON schema, imperative 'Do not ...' style, grounding in the "
                     "request, no duplicate phrase, Translation QA of every language.")
            dr = authoring.draft(req, provider=prov)
            box.update(label=f"Draft {dr['phrase_id']} stored as PENDING ({dr['llm']['provider']}, {dr['machine_s']} s)",
                       state="complete")
        st.session_state["author_pid"] = dr["phrase_id"]
        st.session_state.pop("previews", None)
        st.rerun()

    drafts = state.read_yaml("phrase_drafts.yaml", {"phrases": {}}).get("phrases", {})
    if not drafts:
        ui.note("No drafted phrase in this demo state yet - click Draft warning.", "info")
    else:
        pid = st.session_state.get("author_pid") if st.session_state.get("author_pid") in drafts else list(drafts)[-1]
        ph = drafts[pid]
        stt = ph["status"]
        pend = [lg for lg, s in stt.items() if s != "approved"]
        dl, dr_ = st.columns([7, 5], gap="medium")
        with dl:
            ui.section(f"{pid} · {ph['title']}", ph.get("origin", ""))
            rows = "".join(ui.row(f'{LANG.get(lg, lg)} [{lg}]', [ph["text"][lg]],
                                  ui.pill("approved" if s == "approved" else s.upper(), "pass" if s == "approved" else "warn"))
                           for lg, s in stt.items())
            ui.show(ui.card(f'<p><b>Hazard:</b> {ui.esc(ph.get("hazard", ""))}</p><p class="muted">{ui.esc(ph.get("rationale", ""))}</p>'
                            + rows + f'<div style="margin-top:.5rem;display:flex;gap:.35rem;flex-wrap:wrap">'
                            f'{data.provenance_pills(ph.get("llm"))}</div>'))
        with dr_:
            ui.section("Human approval", f"{len(pend)} of {len(stt)} languages pending")
            if st.button("RA: approve English source (e-signature)", disabled=stt.get("en") == "approved",
                         type="primary" if stt.get("en") != "approved" else "secondary", use_container_width=True,
                         key="ap_en"):
                authoring.approve_source(pid)
                st.rerun()
            lc = st.columns(5)
            for col, lg in zip(lc, ["de", "fr", "it", "es", "ja"]):
                if col.button(f"{lg.upper()}", disabled=stt.get("en") != "approved" or stt.get(lg) == "approved",
                              use_container_width=True, key=f"ap_{lg}", help=f"Linguist e-signature for {LANG[lg]}"):
                    try:
                        authoring.approve_translation(pid, lg)
                    except PermissionError as exc:
                        st.session_state["author_err"] = str(exc)
                    st.rerun()
            ui.show('<div class="lt-muted">Linguist approvals (one e-signature per language) unlock after the RA '
                    'approves the English source; each runs Translation QA first.</div>')
            if st.session_state.get("author_err"):
                ui.note(st.session_state.pop("author_err"), "fail")
            ui.section("Compile a preview", "only approved phrases can be compiled")
            pc = st.columns(len(PREVIEWS))
            for col, (lab, vid) in zip(pc, PREVIEWS):
                if col.button(lab, use_container_width=True, key=f"pv_{vid}"):
                    with st.spinner(f"Design agent compiling {vid} with {pid} ..."):
                        st.session_state.setdefault("previews", {})[vid] = authoring.preview(pid, vid)
                    st.rerun()
        pvs = st.session_state.get("previews", {})
        if pvs:
            ui.section("Preview results", "Design agent + blind Verify agent")
            cols = st.columns(len(pvs), gap="medium")
            for col, (vid, pr) in zip(cols, pvs.items()):
                with col:
                    if pr["compiled"]:
                        ui.show(f'<div>{ui.pill("compiled", "pass")} {ui.pill("verify " + pr["verdict"], ui.verdict_tone(pr["verdict"]))} '
                                f'<span class="lt-muted" style="white-space:nowrap">{ui.esc(vid.replace("MTC-PB-", ""))} · '
                                f'min. type {pr.get("min_font_pt", 0):.1f} pt</span></div>')
                        img = data.image_bytes(pr["png"], width=1100)
                        if img:
                            st.image(img, use_column_width=True)
                    else:
                        ui.show(ui.card(f'<div>{ui.pill("refused - " + pr["blocked_by"], "fail")} <b>{ui.esc(vid)}</b></div>'
                                        f'<p style="margin-top:.4rem">{ui.esc(pr["reason"])}</p>'))
ui.footer()
