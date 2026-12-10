"""LabelTwin Cockpit - Streamlit entry point (synthetic demo data).

Run:   python -m streamlit run app.py --server.headless true --server.port 8501

This file sets the page frame shared by all pages: wide layout, theme CSS, the navigation, and
the sidebar with the live demo state (active symbol packs, implemented changes, ledger
integrity), the LLM provider choice and the demo reset. The pages live in ``screens/`` (not ``pages/``: Streamlit would also run its legacy pages/ discovery next to st.navigation); all
numbers come from the LabelTwin engine (``labeltwin/``) and its output under ``out/``.
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

ASSETS = Path(__file__).resolve().parent / "cockpit" / "assets"
st.set_page_config(page_title="LabelTwin Cockpit", page_icon=str(ASSETS / "favicon.png"), layout="wide",
                   initial_sidebar_state="expanded")

from cockpit import data, jobs, ui  # noqa: E402  (after set_page_config)
from labeltwin import llm, state  # noqa: E402
from labeltwin.textfmt import fmt_counts  # noqa: E402



def _pages():
    P = st.Page
    return {
        "Portfolio": [P("screens/1_cockpit.py", title="Cockpit", icon=":material/space_dashboard:", default=True),
                      P("screens/2_knowledge_graph.py", title="Knowledge Graph", icon=":material/hub:",
                        url_path="knowledge-graph")],
        "Change control": [P("screens/3_regwatch_impact.py", title="Reg-Watch & Impact", icon=":material/policy:",
                             url_path="reg-watch"),
                           P("screens/4_prompt_to_label.py", title="Prompt-to-Label", icon=":material/edit_note:",
                             url_path="prompt")],
        "Assurance": [P("screens/5_label_inspector.py", title="Label Inspector", icon=":material/document_scanner:",
                        url_path="inspector"),
                      P("screens/6_translation_qa.py", title="Translation QA", icon=":material/translate:",
                        url_path="translation-qa"),
                      P("screens/7_validation.py", title="Validation", icon=":material/verified:", url_path="validation"),
                      P("screens/8_audit_trail.py", title="Audit Trail", icon=":material/receipt_long:",
                        url_path="audit-trail")],
    }


def _sidebar() -> None:
    sig = data.state_sig()
    act = state.active()
    chg = state.changes()
    chain = data.chain(sig)
    eu = act["symbol_pack"]["EU"]
    eu_txt = "A1:2025 - EU REP" if eu.endswith("A1:2025") else "2021 - EC REP"
    marks = " ".join(f'{c}&nbsp;<span class="{"ok" if c in chg else "warn"}">'
                     f'{"done" if c in chg and chg[c]["status"].startswith("approved") else "impl." if c in chg else "open"}'
                     f'</span>' for c in ("C1", "C2", "C3"))
    led = (f'<span class="ok">INTACT</span> · {chain["count"]}' if chain["ok"]
           else f'<span class="bad">BROKEN / unreadable</span> at record {chain["first_bad_index"]}')
    with st.sidebar:
        ui.show(f"""<div class="lt-side panel"><h4>Live demo state</h4>
            <div class="row"><span>EU symbol pack</span><b>{eu_txt}</b></div>
            <div class="row"><span>US / JP symbol pack</span><b>2021</b></div>
            <div class="row"><span>Changes</span><span>{marks}</span></div>
            <div class="row"><span>Audit ledger</span><span>{led}</span></div></div>""")
        # The choice lives in session_state["provider"] and only the user's pick changes it: the widget has its own
        # key and stable labels, so a new Gemini model in the Studio or a key added to .env never switches it (Streamlit
        # would rebuild the widget and reset it to the first option, the cloud model).
        opts = (["gemini"] if llm.gemini_configured() else []) + ["ollama", "rules"]
        choice = st.session_state.get("provider")
        if choice not in opts:
            if choice is None:          # first visit: the shared default (the Studio's choice, else the probe's)
                dp = llm.default_provider()
                choice = dp if dp in opts else "rules"
            else:                       # chosen before, no longer offered (the Gemini key went away): stay local
                choice = data.local_provider()
            st.session_state["provider"] = choice

        def _picked() -> None:
            st.session_state["provider"] = st.session_state["provider_pick"]

        st.selectbox("Language model for language tasks", opts, index=opts.index(choice), key="provider_pick",
                     on_change=_picked, format_func=data.provider_label,
                     help="Used only for language understanding (Reg-Watch summary, prompt parsing, phrase drafting, "
                          "translation explanations). Every answer is schema-validated and rule-checked; on failure or "
                          "timeout LabelTwin falls back to deterministic rules and records why.")
        if choice == "gemini":
            g = llm.gemini_status()
            ui.show(f'<div class="lt-side"><span class=ok>Gemini API</span> · {ui.esc(g["label"])} (cloud) — prompts '
                    f'leave this computer; choose the model in LabelTwin Studio</div>')
        if choice == "ollama":
            o = data.ollama_status()
            ok = o["up"] and any(m.startswith(o["model"].split(":")[0]) for m in o["models"])
            ui.show(f'<div class="lt-side">{"<span class=ok>Ollama server up</span> · " + ui.esc(o["model"]) + " (local, private)" if ok else "<span class=warn>Ollama not reachable</span> — rules fallback will be used"}</div>')
        with st.popover("Reset demo to baseline", use_container_width=True):
            st.markdown("Rebuilds the 45 baseline **v1** labels (EU symbol pack 2021, EC REP), the knowledge graph "
                        "and a fresh ledger. Evaluation results in `out/eval/` are kept. About 15-20 s.")
            if st.button("Reset now", type="primary", use_container_width=True):
                with st.spinner("Recompiling and verifying the 45 baseline labels ..."):
                    res = jobs.run("reset", timeout=300)
                provider = st.session_state.get("provider")
                st.session_state.clear()
                st.session_state["provider"] = provider
                st.session_state["flash"] = (f"Demo reset: {res.get('compiled', 0)} labels compiled and verified "
                                             f"({fmt_counts(res.get('verdicts'))}) in {res.get('wall_s')} s."
                                             if res.get("ok") else f"Reset failed: {res.get('error')}")
                st.rerun()
        ui.show('<div class="lt-side motto"><b>AI proposes · rules verify · humans approve.</b><br>'
                'Synthetic demo data - not real labeling.</div>')


ui.inject_css()
st.logo(str(ASSETS / "logo.png"))
nav = st.navigation(_pages())
ui.active_nav(nav.url_path)
_sidebar()
if st.session_state.get("flash"):
    st.toast(st.session_state.pop("flash"))
nav.run()
