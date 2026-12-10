"""Page 6 - Translation QA: a returned translation job is checked by rules (termbase, missing / untranslated,
placeholders, locale number format, script, punctuation, fit in the real template at minimum type size) before
any linguist signs. Optional LLM explanations are advisory and never change a finding."""
from __future__ import annotations

import hashlib

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yaml

from cockpit import data, jobs, ui, views
from labeltwin import changes, state
from labeltwin import config as C
from labeltwin import masterdata, translate_qa

JOBS = {"Vendor return TJ-2026-031 (as received)": C.DATA / "demo_translations" / "TJ-2026-031_returned.yaml",
        "Linguist-corrected TJ-2026-031": C.DATA / "demo_translations" / "TJ-2026-031_corrected.yaml"}
CHECK_NAMES = {"termbase": "Termbase", "missing": "Missing", "untranslated": "Untranslated", "placeholder": "Placeholder",
               "number_format": "Number format", "overflow": "Overflow (fit)", "script": "Script",
               "punctuation": "Punctuation", "whitespace": "Whitespace", "style": "Style (register)"}


@st.cache_data(show_spinner=False, max_entries=16)
def run_qa(sha: str, text: str, sig: str) -> dict:
    return translate_qa.run_job(yaml.safe_load(text))


ui.banner("Translation QA", "Returned translations are checked by rules before any linguist signs: termbase, "
          "placeholders, number formats, script, punctuation and fit in the real template at minimum type size.")
choice = st.radio("Translation job", list(JOBS) + ["Upload a job file (YAML)"], horizontal=True, key="tqa_job")
if choice in JOBS:
    path = JOBS[choice]
    text, fname = path.read_text(encoding="utf-8"), data.rel(path)
else:
    f = st.file_uploader("Translation job (YAML, same structure as data/demo_translations/)", type=["yaml", "yml"])
    if f is None:
        ui.note("Upload a translation job file to check it.", "info")
        ui.footer()
        st.stop()
    text, fname = f.getvalue().decode("utf-8"), f.name
sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
try:
    job_doc = yaml.safe_load(text)
    problems = translate_qa.job_errors(job_doc)
    if problems:
        raise translate_qa.InvalidJob("; ".join(problems))
    res = run_qa(sha, text, data.file_sig(C.PHRASES / "termbase.yaml"))
except Exception as exc:  # noqa: BLE001 - an uploaded file must never crash the page
    msg = str(exc).splitlines()[0][:300] if str(exc) else type(exc).__name__
    ui.note(f"Not a valid translation job file ({fname}): {msg}. Expected the structure of "
            "data/demo_translations/*.yaml: job, target_langs [list], phrases {id: {source, target {lang: text}}}.",
            "fail")
    ui.footer()
    st.stop()

ok = res["errors"] == 0
ui.tiles([{"label": "Verdict", "value": ui.pill(res["verdict"].split(" - ")[0], "pass" if ok else "fail"),
           "sub": res["verdict"].split(" - ")[1] if " - " in res["verdict"] else f"job {res['job']}"},
          {"label": "Errors", "value": f"{res['errors']}", "sub": f"{res['warnings']} warnings"},
          {"label": "Languages with errors", "value": f"{len(res['languages_with_errors'])}<small> of {len(yaml.safe_load(text).get('target_langs', []))}</small>",
           "sub": ", ".join(res["languages_with_errors"]) or "none"},
          {"label": "Phrase × language pairs checked", "value": f"{res['pairs_checked']}", "sub": f"{res['phrases']} phrases · {fname}"},
          {"label": "Machine time", "value": f"{res['machine_ms']:.0f}<small> ms</small>", "sub": "rules only - deterministic"}])

finds = res["findings"]
if finds:
    tb = next((x for x in finds if x["check"] == "termbase"), None)
    fl, fr = st.columns([7, 5], gap="medium")
    with fl:
        if tb:
            md = masterdata.load()
            tid = next((k for k in md.termbase if k in tb["message"]), "")
            term = md.termbase.get(tid, {})
            ui.section("Termbase inconsistency flagged", f"{tb['phrase_id']} [{tb['lang']}] · {tid} {term.get('concept', '')}")
            ui.show(ui.card(
                ui.kv([("Source (EN)", tb["source"]), ("Returned translation", tb["target"]),
                       ("Finding", tb["message"]), ("Termbase suggestion", tb.get("suggestion") or "-"),
                       ("Approved term per language", " · ".join(f"{k}: {v}" for k, v in term.get("approved", {}).items()))])
                + '<p class="muted" style="margin-top:.4rem">The linguist cannot approve this language until the '
                  'error is fixed; the rules are authoritative, an LLM may only explain.</p>'))
    with fr:
        ui.section("Findings by check")
        bc = pd.Series([CHECK_NAMES.get(x["check"], x["check"]) for x in finds]).value_counts().sort_values()
        fig = go.Figure(go.Bar(x=bc.values, y=bc.index, orientation="h", marker=dict(color=ui.SERIES[0], cornerradius=4),
                               text=bc.values, textposition="outside", cliponaxis=False,
                               hovertemplate="%{y}: %{x} finding(s)<extra></extra>"))
        ui.plotly_style(fig, height=250, legend=False)
        fig.update_layout(bargap=0.45, margin=dict(l=8, r=28, t=10, b=8))
        fig.update_xaxes(showgrid=False, showticklabels=False)
        st.plotly_chart(fig, use_container_width=True, config=ui.PLOTLY_CONFIG)

    ui.section(f"All findings ({len(finds)})", "rules are authoritative; suggestions come from the termbase and the source")
    expl = st.session_state.get("tqa_expl", {}).get(sha, {})
    rows = [{"ID": x["id"], "Phrase": x["phrase_id"], "Lang": x["lang"], "Check": CHECK_NAMES.get(x["check"], x["check"]),
             "Severity": x["severity"], "Finding": x["message"], "Returned text": x["target"] or "(empty)",
             "Suggestion": x.get("suggestion") or "", "Explanation (LLM, advisory)": expl.get(x["id"], "")} for x in finds]
    cols = [c for c in rows[0] if c != "Explanation (LLM, advisory)" or any(expl.values())]
    ui.show(ui.table(rows, cols=cols, nowrap=("ID", "Phrase", "Lang", "Check", "Severity"), max_height=440))
    prov = data.provider()
    if st.button(f"Explain findings for the linguist · {data.PROVIDER_LABELS[prov]}", key="tqa_explain"):
        with st.status("Translate agent is writing plain-language explanations ...", expanded=False) as box:
            ex = translate_qa.run_job(yaml.safe_load(text), explain=True, provider=prov)
            st.session_state.setdefault("tqa_expl", {})[sha] = {x["id"]: x.get("explanation") or "" for x in ex["findings"]}
            box.update(label=f"Explanations by {(ex.get('llm') or {}).get('provider')} - findings unchanged", state="complete")
        st.rerun()
else:
    ui.note("No findings: every phrase and language passed all checks - ready for linguist e-signatures.", "pass")

# ----------------------------------------------------------------------------- change C3 from the corrected job
job = yaml.safe_load(text)
if ok and job.get("change_order") == "CO-0003" and choice in JOBS:
    c3 = state.changes().get("C3")
    co3 = state.change_orders().get("CO-0003", {})
    ui.section("Change C3 - implement the approved translation", f"CO-0003 ({co3.get('status', '?')}): "
               f"{co3.get('title', '')}")
    if not c3:
        st.caption("Simulated linguist e-signatures per language, then the 15 box labels (US, EU, JP) are recompiled, "
                   "blind-verified and redlined; RA + QA release them afterwards.")
        if st.button("Implement C3 with this translation job (linguist e-signatures, recompile, verify, redline)",
                     type="primary", key="c3_go"):
            with st.status("Implementing C3 (CO-0003) ...", expanded=True) as box:
                out = jobs.run("implement-change", "C3", timeout=900, on_event=views.Progress(box))
                box.update(label=(f"C3 implemented in {out.get('wall_s')} s" if out.get("ok") else
                                  f"C3 not implemented: {out.get('refused') or out.get('error')}"),
                           state="complete" if out.get("ok") else "error")
            if out.get("ok"):
                st.rerun()
    else:
        r3 = c3["result"]
        done = c3["status"].startswith("approved")
        ui.tiles([{"label": "New label versions", "value": f"{r3['compiled']}",
                   "sub": " · ".join(f"{k} {v}" for k, v in c3["impact"]["by_market"].items())},
                  {"label": "Languages", "value": f"{len(c3['impact']['languages'])}",
                   "sub": ", ".join(c3["impact"]["languages"])},
                  {"label": "Blind verification", "value": " · ".join(f"{v}<small> {k}</small>" for k, v in r3["verdicts"].items()),
                   "pill": ui.pill("all pass", "pass") if set(r3["verdicts"]) == {"PASS"} else ui.pill("check", "fail")},
                  {"label": "Machine time", "value": f"{c3['timing_s']['total']}<small> s</small>",
                   "sub": f"status: {c3['status']}"}])
        if not done and st.button("Approve & release C3 (RA + QA e-signatures)", key="c3_release"):
            changes.approve_change("C3")
            st.rerun()
        red = next((x for x in r3["redlines"] if x["variant_id"] == "MTC-PB-3015_EU_BOX"), r3["redlines"][0])
        img = data.image_bytes(red["png"], width=1700)
        if img:
            st.image(img, use_column_width=True)

with st.expander("Termbase (approved terms and known non-approved variants)", expanded=not finds):
    md = masterdata.load()
    langs = ["en", "de", "fr", "it", "es", "ja"]
    tb = [{"ID": k, "Concept": t["concept"], **{lg: t["approved"].get(lg, "") for lg in langs},
           "Non-approved variants": "; ".join(f"{lg}: {', '.join(v)}" for lg, v in t.get("forbidden", {}).items())}
          for k, t in md.termbase.items()]
    ui.show(ui.table(tb, nowrap=("ID",)))
    ui.show(f'<div class="lt-muted">Termbase {md.termbase_meta.get("termbase_id")} v{md.termbase_meta.get("version")} - '
            'demo translations, linguist approval required in production.</div>')
ui.footer()
