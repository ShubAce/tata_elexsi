"""Page 8 - Audit Trail: the hash-chained ledger (filters, record inspector, e-signatures), the anchor file and
the released-artifact check, and a tamper simulation on an in-memory COPY: edit, edit + re-hash, delete, truncate
the newest records, forge + re-chain, append a forged approval. A hash chain alone misses the last three; the
anchor file (approvals, releases) catches them - an attacker who also rewrites the anchor file is not caught
(external anchoring needed). The ledger file itself is never modified by this page."""
from __future__ import annotations

import copy

import streamlit as st

from cockpit import data, ui, views
from labeltwin import ledger

ui.banner("Audit Trail", "Every compile, verification, decision and e-signature is a record in a hash-chained "
          "ledger; approvals and releases are also anchored in a separate file.")
sig = data.state_sig()
recs = data.ledger_records(sig)
chain = data.chain(sig)
arts = data.artifacts(sig)
if not recs:
    ui.note("The ledger is empty - reset the demo baseline from the sidebar.", "warn")
    st.stop()
human = [r for r in recs if r.get("actor", {}).get("type") == "human"]
ui.tiles([{"label": "Chain integrity", "value": ui.pill("INTACT" if chain["ok"] else "BROKEN", "pass" if chain["ok"] else "fail"),
           "sub": ("sha256 over canonical JSON incl. prev_hash, recomputed for every record" if chain["ok"] else
                   f"first problem at record {chain['first_bad_index']}: {chain['problems'][0]['issue'][:90]}")},
          {"label": "Records", "value": f"{chain['count']:,}",
           "sub": f"{len({r['event'] for r in recs})} event types · {chain.get('anchors', {}).get('count', 0)} anchored"},
          {"label": "Released artifacts", "value": ui.pill("MATCH" if arts["ok"] else "MODIFIED", "pass" if arts["ok"] else "fail"),
           "sub": (f"{arts['checked']} e-signed label versions = the files on disk (sha256)" if arts["ok"] else
                   arts["problems"][0]["issue"][:110])},
          {"label": "Human e-signatures", "value": f"{len(human)}",
           "sub": "simulated e-signatures (not Part 11 compliant): name, role, meaning, time"},
          {"label": "Head hash", "value": f'<span class="lt-mono" style="font-size:.95rem">{chain["head"][:16]}…</span>',
           "sub": f"genesis {ledger.GENESIS[:8]}… → record #{recs[-1]['seq']}"}])

tab1, tab2, tab3 = st.tabs(["Ledger", "E-signatures", "Tamper test (on a copy)"])
with tab1:
    f1, f2, f3 = st.columns([4, 2, 4], gap="medium")
    evs = sorted({r["event"] for r in recs})
    pick = f1.multiselect("Event types", evs, default=[], placeholder="all event types", key="aud_events")
    who = f2.selectbox("Actor", ["all", "agents", "humans", "system"], key="aud_actor")
    q = f3.text_input("Search in summary or actor", key="aud_q", placeholder="e.g. C1, MTC-PB-3015_EU_BOX, FAIL")
    sel = [r for r in recs if (not pick or r["event"] in pick)
           and (who == "all" or r.get("actor", {}).get("type") == {"agents": "agent", "humans": "human", "system": "system"}[who])]
    df = views.ledger_df(list(reversed(sel)))
    if q:
        m = df["Summary"].str.contains(q, case=False, regex=False) | df["Actor"].str.contains(q, case=False, regex=False)
        df = df[m]
    ui.show(ui.table(df.to_dict("records"), nowrap=("#", "Event", "Hash", "Prev"), max_height=440))
    ui.show(f'<div class="lt-muted">{len(df)} of {len(recs)} records shown, newest first.</div>')
    ui.section("Record inspector", "the stored record and its link to the previous record")
    seqs = [r["seq"] for r in recs]
    default = next((r["seq"] for r in reversed(recs) if r["event"] == "approved"), seqs[-1])
    s = st.columns([2, 10])[0].number_input("Record #", min_value=seqs[0], max_value=seqs[-1], value=default, step=1,
                                             key="aud_seq")
    by_seq = {r["seq"]: r for r in recs}
    rec = by_seq.get(int(s), recs[-1])
    prev = by_seq.get(rec["seq"] - 1)
    ok_hash = ledger.record_hash(rec) == rec["hash"]
    ok_link = rec["prev_hash"] == (prev["hash"] if prev else ledger.GENESIS)
    il, ir = st.columns([5, 7], gap="medium")
    with il:
        ui.show(ui.card(ui.kv([("Event", rec["event"]), ("Time (UTC)", rec["ts"]), ("Actor", views.actor_text(rec)),
                               ("Summary", views.event_summary(rec)),
                               ("prev_hash", f'<span class="lt-mono">{rec["prev_hash"][:32]}…</span> '
                                             + ui.pill("matches previous record" if ok_link else "BROKEN LINK", "pass" if ok_link else "fail")),
                               ("hash", f'<span class="lt-mono">{rec["hash"][:32]}…</span> '
                                        + ui.pill("recomputed = stored" if ok_hash else "MISMATCH", "pass" if ok_hash else "fail"))],
                              raw=True)))
    with ir:
        st.json(rec, expanded=True)

with tab2:
    sig_rows = [{"#": r["seq"], "Signed at (UTC)": r["actor"]["signature"]["signed_at"], "Signed by": r["actor"]["signature"]["signed_by"],
                 "Role": r["actor"]["signature"]["role"], "Meaning": r["actor"]["signature"]["meaning"],
                 "What": views.event_summary(r), "Method": r["actor"]["signature"]["method"]} for r in reversed(human)]
    ui.show(ui.table(sig_rows, nowrap=("#", "Signed at (UTC)", "Role"), max_height=460))
    ui.note("E-signatures are simulated (no identity verification, no re-authentication) and not Part 11 compliant: "
            "they show the manifest fields — signer, role, meaning, time — bound to the artifact hashes in the record. "
            "Not a validated system.", "info")

with tab3:
    ui.section("What happens if someone edits the audit trail?", "the test runs on an in-memory copy - the ledger file is untouched")
    anchors = ledger.anchor_path()
    body = recs[:-1]                     # not the head record: its successor shows the broken link
    release_sigs = [r for r in reversed(body) if r["event"] == "approved" and r["payload"].get("variants")]
    other_sigs = [r for r in reversed(body) if r["event"] == "approved" and not r["payload"].get("variants")]
    failed = [r for r in reversed(body) if r["event"] == "verify" and r["payload"].get("verdict") == "FAIL"]
    cand = release_sigs[:1] + failed[:1] + other_sigs[:1] + \
        [r for r in reversed(body) if r["event"] == "released"][:1] + recs[-1:]
    cand = list({r["seq"]: r for r in cand}.values())
    labels = {r["seq"]: f'#{r["seq"]} {r["event"]} - {ui.trunc(views.event_summary(r), 90)}' for r in cand}
    ATTACKS = ["Edit the record", "Edit and re-compute its hash", "Delete the record",
               "Forge it and re-chain every later record", "Truncate: delete the newest records from the last release on",
               "Append a forged QA approval at the end"]
    t1, t2 = st.columns([6, 4], gap="medium")
    target = t1.selectbox("Record to tamper with", list(labels), format_func=labels.get, key="tamper_rec")
    attack = t2.radio("Attack", ATTACKS, key="tamper_kind")
    if st.button("Run tamper test on a copy", type="primary", key="tamper_go"):
        cp = copy.deepcopy(recs)
        i = next(k for k, r in enumerate(cp) if r["seq"] == target)
        r = cp[i]
        if attack.startswith("Delete the record"):
            change = f"record #{target} ({r['event']}) deleted"
            del cp[i]
        elif attack.startswith("Truncate"):
            last = max((k for k, x in enumerate(cp) if x["event"] in ledger.ANCHORED), default=len(cp) - 1)
            change = f"the newest {len(cp) - last} record(s) deleted (#{cp[last]['seq']} to #{cp[-1]['seq']})"
            cp = cp[:last]
        elif attack.startswith("Append"):
            forged = {"seq": cp[-1]["seq"] + 1, "ts": cp[-1]["ts"], "event": "approved",
                      "actor": ledger.e_signature("QA manager (forged)", "Quality Assurance", "Approved for release"),
                      "payload": {"object": "forged release approval", "decision": "approved"}, "prev_hash": cp[-1]["hash"]}
            forged["hash"] = ledger.record_hash(forged)
            cp.append(forged)
            change = f"forged QA approval appended as record #{forged['seq']} with a valid link and hash"
        else:
            if r["event"] == "verify":
                change = f"payload.verdict: {r['payload'].get('verdict')} → PASS (hide a failed verification)"
                r["payload"]["verdict"] = "PASS"
                r["payload"]["failed_checks"] = []
            elif r["event"] == "approved":
                old = r["actor"]["signature"]["signed_by"]
                change = f"signature.signed_by: {old} → QA manager (forged)"
                r["actor"]["signature"]["signed_by"] = "QA manager (forged)"
            else:
                change = "payload.note added: 'released without approval'"
                r["payload"]["note"] = "released without approval"
            if attack.startswith("Edit and re-compute"):
                r["hash"] = ledger.record_hash(r)
                change += "; the record's own hash is recomputed to hide the edit"
            elif attack.startswith("Forge"):
                for k in range(i, len(cp)):
                    if k > i:
                        cp[k]["prev_hash"] = cp[k - 1]["hash"]
                    cp[k]["hash"] = ledger.record_hash(cp[k])
                change += f"; then every hash from #{target} to #{cp[-1]['seq']} is re-computed (re-chained)"
        res_chain = ledger.verify_chain(records=cp, anchors=False)
        res = ledger.verify_chain(records=cp, anchors=anchors)
        st.session_state["tamper_res"] = {"change": change, "res": res, "chain_only": res_chain,
                                          "orig": ledger.verify_chain()}
    tr = st.session_state.get("tamper_res")
    if tr:
        res, orig, co = tr["res"], tr["orig"], tr.get("chain_only", tr["res"])
        rl, rr = st.columns([6, 6], gap="medium")
        with rl:
            chain_txt = (ui.pill("hash chain alone: BROKEN", "fail") if not co["ok"] else
                         ui.pill("hash chain alone: re-verifies", "warn"))
            if not res["ok"]:
                probs = "".join(ui.row(f"record index {p['index']}", p["issue"], ui.pill("detected", "fail"))
                                for p in res["problems"][:6])
                verdict = (f'<p>{ui.pill("COPY: TAMPERING DETECTED", "fail")} {chain_txt} first bad record index '
                           f'{res["first_bad_index"]} · {len(res["problems"])} problem(s)</p>' + probs)
            else:
                verdict = (f'<p>{ui.pill("COPY: NOT DETECTED", "warn")} {chain_txt}</p>'
                           '<p class="muted">Only records after the last anchored approval / release were changed. A hash '
                           'chain cannot reveal that the newest records were removed; anchoring the head externally '
                           '(time-stamp authority, WORM storage) closes this gap - not done in the PoC.</p>')
            if co["ok"] and not res["ok"]:
                verdict += ('<p class="muted">The hash chain alone re-verifies this copy - the anchor file (approvals and '
                            'releases, written by LabelTwin) reveals it.</p>')
            ui.show(ui.card(f'<p><b>Tampering:</b> {ui.esc(tr["change"])}</p>' + verdict,
                            title="Check of the tampered copy (chain + anchors)"))
        with rr:
            ui.show(ui.card(f'<p>{ui.pill("LEDGER FILE: INTACT" if orig["ok"] else "LEDGER FILE: BROKEN", "pass" if orig["ok"] else "fail")}</p>'
                            f'<p class="muted">The real ledger was re-verified: {orig["count"]} records, head '
                            f'<span class="lt-mono">{orig["head"][:24]}…</span>, {orig.get("anchors", {}).get("count", 0)} '
                            'anchors. Re-computing one record\'s hash does not help: the next record still points to the old '
                            'hash. Re-chaining or truncating is caught by the anchors - unless the anchor file is rewritten '
                            'too, which only an external anchor prevents (README limitations).</p>',
                            title="Original ledger"))
ui.footer()
