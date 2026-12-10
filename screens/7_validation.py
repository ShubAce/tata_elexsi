"""Page 7 - Validation: seeded-defect evaluation of the blind Verify agent (per-class n, recall, exact
Clopper-Pearson 95 % lower bounds, hold-out classes separated, false-alarm upper bound) at LABEL level and at
ARTWORK (cluster) level side by side, the two independent QA adversarial sets (before / after their fixes),
throughput as the median and range of repeated measurements with a linear scale projection, and the measured
machine time of the showcase changes (median and range of the logged runs). Read from out/eval/."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cockpit import data, ui
from labeltwin import state
from labeltwin.eval import stats
from labeltwin.textfmt import fmt_counts

ui.banner("Validation", "Seeded-defect evaluation of the blind Verify agent on our synthetic test set: per-class "
          "recall with exact 95 % bounds at label and artwork level, hold-out classes, false alarms, throughput.")
ev = data.eval_summary()
pc = data.per_class_df()
if not ev or pc is None:
    ui.note("No evaluation results in out/eval/ - run `python -m labeltwin eval` (about 6.5 minutes).", "warn")
    st.stop()

cm, ho, mj, cl, gate = ev["critical_main"], ev["holdout"], ev["major"], ev["clean"], ev["gate"]
art = ev.get("artwork_level", {})
acm, acl = art.get("critical_main", {}), art.get("clean", {})
pct = lambda x, nd=2: f"{x * 100:.{nd}f}"  # noqa: E731
lots = ev["protocol"]["clean_lots_per_variant"]
ui.tiles([
    {"label": "Critical seeded defects caught", "value": f"{cm['caught']:,}<small> / {cm['n']:,}</small>",
     "sub": f"{cm['classes']} classes × {ev['protocol']['per_class']} · 95 % lower bound {pct(cm['lower_95_one_sided'])} % "
            f"(label level) · {pct(acm.get('lower_95_one_sided', 0))} % ({acm.get('n_units', 0)} artwork units)",
     "accent": True},
    {"label": "False alarms on clean labels", "value": f"{cl['false_alarms']}<small> / {cl['n_clean']}</small>",
     "sub": f"{acl.get('n_artworks', 0)} artworks × {lots} lots · upper bound {pct(cl['upper_95_one_sided'])} % (labels) · "
            f"{pct(acl.get('upper_95_one_sided', 1))} % ({acl.get('n_artworks', 0)} artworks)"},
    {"label": "Hold-out classes", "value": f"{ho['caught']}<small> / {ho['n']}</small>",
     "sub": f"{ho['classes']} classes excluded from development runs; same check families as D02 / D05 · "
            f"LB {pct(ho['lower_95_one_sided'])} %"},
    {"label": "Major / company-policy classes", "value": f"{mj['caught']}<small> / {mj['n']}</small>",
     "sub": f"{mj['classes']} classes · LB {pct(mj['lower_95_one_sided'])} %"},
    {"label": "Go-live gate (≥ 99.5 % · ≤ 5 %)",
     "value": ui.pill("MET - label level" if gate["passed"] else "NOT MET", "pass" if gate["passed"] else "fail"),
     "sub": ("artwork level: " + ("met" if gate.get("passed_artwork_level") else
                                  f"not met - {acl.get('n_artworks', 0)} clean artworks give a false-alarm bound of "
                                  f"{pct(acl.get('upper_95_one_sided', 1), 1)} % ({gate.get('min_clean_artworks_zero_fa_for_target', 59)} needed)")
             + " · in-distribution synthetic labels")},
])

left, right = st.columns([7, 5], gap="medium")
with left:
    ui.section("Recall and 95 % lower bound per class", "dot = observed recall · bar = exact one-sided Clopper-Pearson interval")
    pooled = [(f"All {cm['classes']} critical classes pooled", cm, "pooled"), (f"{ho['classes']} hold-out classes pooled", ho, "pooled"),
              (f"{mj['classes']} major / policy classes pooled", mj, "pooled")]
    items = [(f"{lab}", r["caught"], r["n"], r["lower_95_one_sided"], g) for lab, r, g in pooled if r["n"]]
    for grp, gname in (("critical", "critical"), ("major", "major"), ("holdout", "hold-out")):
        sub = pc[(pc["group"] == "holdout") if grp == "holdout" else ((pc["group"] == "main") & (pc["severity"] == grp))]
        items += [(f"{r['class']} {r['title']}", int(r["caught"]), int(r["n"]), float(r["lower_95_one_sided"]), gname)
                  for _, r in sub.iterrows()]
    colors = {"pooled": ui.NAVY, "critical": ui.SERIES[0], "major": ui.SERIES[3], "hold-out": ui.SERIES[2]}
    names = {"pooled": "pooled groups", "critical": "critical class", "major": "major / policy class",
             "hold-out": "hold-out class"}
    fig = go.Figure()
    seen = set()
    ylabels = [it[0] if len(it[0]) <= 48 else it[0][:46] + "…" for it in items]
    for (lab, k, n, lb, g), yl in zip(items, ylabels):
        rec = k / n
        fig.add_trace(go.Scatter(x=[lb, rec], y=[yl, yl], mode="lines", line=dict(color=colors[g], width=2),
                                 hoverinfo="skip", showlegend=False))
        fig.add_trace(go.Scatter(x=[rec], y=[yl], mode="markers", marker=dict(color=colors[g], size=9,
                                 line=dict(color="#FFFFFF", width=2)), name=names[g], showlegend=g not in seen,
                                 customdata=[[k, n, lb * 100]],
                                 hovertemplate=f"{lab}<br>caught %{{customdata[0]}}/%{{customdata[1]}} · recall "
                                               f"%{{x:.1%}}<br>95 % lower bound %{{customdata[2]:.2f}} %<extra></extra>"))
        seen.add(g)
    fig.add_vline(x=gate["critical_recall_lower_bound"], line=dict(color=ui.GOLD, width=2))
    # the gate line is named in the legend (no free-floating annotation that could collide with it)
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", line=dict(color=ui.GOLD, width=2),
                             name=f"go-live gate {gate['critical_recall_lower_bound']:.1%}", hoverinfo="skip"))
    ui.plotly_style(fig, height=24 * len(items) + 130)
    fig.update_yaxes(autorange="reversed", tickfont=dict(size=12))
    fig.update_xaxes(range=[0.955, 1.003], tickformat=".0%", dtick=0.01, title="recall (axis starts at 95.5 %)")
    fig.update_layout(legend=dict(y=1.0, yanchor="bottom", x=0.0, xanchor="left", orientation="h"),
                      margin=dict(l=8, r=16, t=62, b=8))
    st.plotly_chart(fig, use_container_width=True, config=ui.PLOTLY_CONFIG)
with right:
    ui.section("Pooled evidence", "exact binomial bounds - label level and artwork (cluster) level")
    grp = [(f"Critical ({cm['classes']} classes)", cm, art.get("critical_main")),
           (f"Hold-out ({ho['classes']} classes)", ho, art.get("holdout")),
           (f"Major / policy ({mj['classes']} classes)", mj, art.get("major"))]
    rows = [{"Group": g, "Labels caught": f"{r['caught']:,} / {r['n']:,}", "LB labels": f"{pct(r['lower_95_one_sided'])} %",
             "Artworks caught": f"{a['caught_units']:,} / {a['n_units']:,}" if a else "-",
             "LB artworks": f"{pct(a['lower_95_one_sided'])} %" if a else "-"} for g, r, a in grp if r["n"]]
    rows.append({"Group": "Clean: false alarms", "Labels caught": f"{cl['false_alarms']} / {cl['n_clean']}",
                 "LB labels": f"UB {pct(cl['upper_95_one_sided'])} %",
                 "Artworks caught": f"{acl.get('false_alarm_artworks', 0)} / {acl.get('n_artworks', 0)}",
                 "LB artworks": f"UB {pct(acl.get('upper_95_one_sided', 1))} %"})
    ui.show(ui.table(rows, num=("Labels caught", "LB labels", "Artworks caught", "LB artworks"), emphasis=(0,)))
    qa = ev.get("qa_adversarial")
    if qa:
        bf = qa["before_fix"]
        ui.show(ui.card(ui.kv([
            ("Independent QA set", f"{qa['n']} defect types the generator does not produce (QA pass, 2026-11-30)"),
            ("Before the fixes", f"{bf['blocked']} / {bf['n']} blocked - not blocked: {', '.join(bf['not_blocked'])}"),
            ("After the fixes", f"{qa['blocked']} / {qa['n']} blocked, {qa['localised']} with the right clause; control "
                                f"(legal GS1 order) {'passes' if qa['control_pass'] else 'FAILS'}"),
            ("Read as", "a regression set - the fixes were made against exactly these findings, so it no longer "
                        "measures generalisation")]), title="Independent QA adversarial set 1"))
    qa2 = ev.get("qa2_adversarial")
    if qa2:
        b2 = qa2["before_fix"]
        ui.show(ui.card(ui.kv([
            ("Second QA pass", f"{qa2['n_new_types']} new defect types + 3 task examples + 3 clean controls"),
            ("Before its fixes", f"{b2['blocked']} / {b2['n']} new types blocked - passed unnoticed: "
                                 f"{', '.join(b2['not_blocked'])} (wrong NP / guidewire / usable length, shipper breakdown, "
                                 "second use-by date, covered 'Rx only')"),
            ("After the fixes", f"{qa2['blocked']} / {qa2['n_new_types']} blocked, {qa2['localised']} with the right clause; "
                                f"controls {'pass' if qa2['control_pass'] else 'FAIL'}"),
            ("Read as", "the before-fix 3 / 9 is the honest generalisation evidence; the set and the new classes "
                        "D20-D23 are regression tests now")]), title="Independent QA adversarial set 2"))
    ui.show(ui.card(ui.kv([
        ("Clean labels", f"{cl['n_clean']} = {ev['protocol']['variants']} artworks × {lots} ERP lots (lots differ only "
                         "in lot, dates and UDI)"),
        ("Independence", "label-level bounds treat labels as independent; artwork-level bounds count one trial per "
                         "artwork / per (class, variant) - more distinct artworks are needed for the artwork-level gate"),
        ("Label-level precision", f"{ev['precision_label_level']:.3f} (depends on the defect prevalence of the test set)"),
        ("Per class (n = 90, 0 misses)", f"lower bound only {pct(stats.cp_lower(90, 90), 1)} % - only the pooled set "
                                          f"reaches the gate ({gate['min_n_zero_miss_for_target']} zero-miss cases)"),
        ("Caught means", ev["protocol"]["definition_caught"]),
        ("Protocol", f"final run seed {ev['protocol']['seed']} ("
                     + ("used by an earlier logged run" if ev['protocol'].get('seed_used_before') else
                        "not used by any earlier logged run") + "); development runs on other seeds without hold-out "
                     f"classes; every run logged in out/eval/runs.jsonl; verifier sources sha256 "
                     f"{ev['protocol']['verifier_sources_sha256']['combined'][:16]}…"),
        ("Run", f"{ev['cases']['total']:,} rendered labels in {ev['run']['wall_s']:.0f} s on {ev['run']['workers']} workers "
                f"({ev['protocol']['ts'].replace('T', ' ').replace('Z', ' UTC')})")]), title="How to read the numbers"))
    with st.expander(f"Validity caveats ({len(ev['validity_caveats'])}) - read before quoting any number", expanded=False):
        for c in ev["validity_caveats"]:
            st.markdown(f"- {c}")

ui.section("Per-class results", "main classes (designed together with the checks) and hold-out classes separated")
NUM = ("n", "Caught", "Recall", "95 % lower bound")


def rows_of(df: pd.DataFrame) -> list[dict]:
    return [{"Class": r["class"], "Seeded defect": str(r["title"]).replace("HOLD-OUT: ", ""), "Severity": r["severity"],
             "Markets": r["markets"].replace("+", " · "), "n": int(r["n"]), "Caught": int(r["caught"]),
             "Recall": f"{float(r['recall']) * 100:.1f} %", "95 % lower bound": f"{float(r['lower_95_one_sided']) * 100:.1f} %"}
            for _, r in df.iterrows()]


t1, t2 = st.columns([8, 5], gap="medium")
with t1:
    ui.show(ui.table(rows_of(pc[pc["group"] == "main"]), num=NUM, nowrap=("Class", "Markets")))
with t2:
    ui.show(ui.table(rows_of(pc[pc["group"] == "holdout"]), cols=["Class", "Seeded defect", "n", "Caught", "Recall",
                                                               "95 % lower bound"], num=NUM))
    ui.show(ui.card('<p>Hold-out classes were excluded from the development runs (they were also seeded in earlier '
                    'final-mode runs). They use the same check families as D02 (GS1 HRI) and D05 (symbol presence), '
                    'so they show that those generic checks generalise to a new mutation - not independent adversarial '
                    'tests. The QA2 before-fix result (3 / 9 new defect types blocked) is the honest generalisation '
                    'evidence.</p>', title="Hold-out classes"))

# ----------------------------------------------------------------------------- throughput
tp = ev["throughput"]
rg, prg = tp.get("range", {}), tp["projection"].get("range", {})
reps = tp.get("repetitions", 1)


def _rng(key: str, nd: int = 3) -> str:
    lo, hi = rg.get(key, [None, None])
    return f" (range {lo:.{nd}f}-{hi:.{nd}f})" if lo is not None and hi > lo else ""


ui.section("Throughput and scale projection", tp["projection"]["basis"])
ui.tiles([{"label": "Blind verify · 1 worker", "value": f"{tp['verify_s_per_label_1_worker']:.3f}<small> s/label</small>",
           "sub": f"median{_rng('verify_s_per_label_1_worker')} · pool of {tp['pool_workers']}: "
                  f"{tp['verify_wall_s_per_label_pool']:.4f} s wall per label ({tp['speedup_verify']}x)"},
          {"label": "Compile · 1 worker", "value": f"{tp['compile_s_per_label_1_worker']:.3f}<small> s/label</small>",
           "sub": f"median{_rng('compile_s_per_label_1_worker')} · "
                  + " · ".join(f"{k} {v:.2f}" for k, v in tp["compile_s_per_label_1_worker_by_market"].items())
                  + f" · pool {tp['compile_wall_s_per_label_pool']:.4f} s ({tp['speedup_compile']}x)"},
          {"label": f"Re-verify {tp['projection']['variants']:,} variants", "value": f"{tp['projection']['reverify_minutes']}<small> min</small>",
           "sub": f"{tp['pool_workers']} workers, linear extrapolation"
                  + (f" · range {prg['reverify_minutes'][0]}-{prg['reverify_minutes'][1]} min" if prg else "")},
          {"label": f"Recompile + re-verify {tp['projection']['variants']:,}", "value":
           f"{tp['projection']['recompile_and_reverify_minutes']}<small> min</small>",
           "sub": (f"range {prg['recompile_and_reverify_minutes'][0]}-{prg['recompile_and_reverify_minutes'][1]} min · "
                   if prg else "") + "machine time only - human review dominates lead time"}])
# per-label rates behind the median projection (the tiles, the slider and the chart agree at 50,000)
rate_v = tp["projection"]["reverify_minutes"] * 60 / tp["projection"]["variants"]
rate_c = tp["projection"]["recompile_and_reverify_minutes"] * 60 / tp["projection"]["variants"]
sl, sc = st.columns([4, 8], gap="medium")
with sl:
    size = st.select_slider("Portfolio size (label variants)", options=list(range(1000, 100001, 1000)),
                            value=int(tp["projection"]["variants"]), format_func=lambda v: f"{v:,}", key="val_size")
    v_min = size * rate_v / 60
    c_min = size * rate_c / 60
    ui.show(ui.card(ui.kv([("Re-verify only", f"{v_min:,.1f} min"), ("Recompile + re-verify", f"{c_min:,.1f} min"),
                           ("Basis", f"measured warm-pool wall time per label × {size:,}")]),
                    title=f"Projection for {size:,} variants"))
with sc:
    xs = list(range(0, 100001, 5000))
    fig2 = go.Figure()
    for nm, per, col in (("re-verify", rate_v, ui.SERIES[0]), ("recompile + re-verify", rate_c, ui.SERIES[1])):
        fig2.add_trace(go.Scatter(x=xs, y=[x * per / 60 for x in xs], mode="lines", name=nm, line=dict(color=col, width=2),
                                  hovertemplate="%{x:,} variants: %{y:.1f} min<extra>" + nm + "</extra>"))
        fig2.add_trace(go.Scatter(x=[size], y=[size * per / 60], mode="markers", showlegend=False,
                                  marker=dict(color=col, size=9, line=dict(color="#FFFFFF", width=2)), hoverinfo="skip"))
        fig2.add_annotation(x=size, y=size * per / 60, text=f"{size * per / 60:.1f} min", showarrow=False,
                            xanchor="right", yanchor="bottom", xshift=-8, yshift=6, bgcolor="rgba(255,255,255,0.92)",
                            font=dict(color=ui.INK, size=12))
    ui.plotly_style(fig2, height=280)
    fig2.update_xaxes(title="label variants", tickformat=",", showgrid=False)
    fig2.update_yaxes(title=f"minutes ({tp['pool_workers']} workers)", showgrid=True, gridcolor=ui.GRID, tickfont=dict(color=ui.MUTED))
    st.plotly_chart(fig2, use_container_width=True, config=ui.PLOTLY_CONFIG)

# ----------------------------------------------------------------------------- change showcase timings
sc_ = ev.get("showcase_changes")
if sc_:
    ts_ = sc_.get("timing_stats") or {}
    nrun = ts_.get("runs", 1)
    ui.section("Measured machine time of the showcase changes",
               f"median of {nrun} showcase run(s) with the same code (python -m labeltwin showcase --approve), last "
               f"{sc_.get('measured_on', '').replace('T', ' ').replace('Z', ' UTC')} · this demo session in its own column")
    live = state.changes()
    rows = []
    for cid in ("C1", "C2", "C3"):
        c = sc_[cid]
        lv = live.get(cid)
        st_ = ts_.get(cid) or {"median": c["machine_time_s"]["total"], "min": c["machine_time_s"]["total"],
                               "max": c["machine_time_s"]["total"]}
        rows.append({"Change": f"{cid} · {c['change_order']}", "Type": c["type"].replace("_", " "),
                     "Affected": f"{c['affected_variants']} variants ({fmt_counts(c['by_market'])})",
                     "Outcome": fmt_counts(c.get("new_versions_verdicts") or c.get("verdicts_after") or {}),
                     "Showcase (median)": f"{st_['median']} s",
                     "Range": f"{st_['min']}-{st_['max']} s" if st_["max"] > st_["min"] else "-",
                     "This session": f"{lv['timing_s']['total']} s" if lv else "-",
                     "Per variant": f"{st_['median'] / c['affected_variants']:.2f} s"})
    ui.show(ui.table(rows, nowrap=("Change", "Showcase (median)", "Range", "This session", "Per variant")))
    ui.show('<div class="lt-muted">Machine time varies by up to +/- 40 % between runs on this laptop (CPU load, '
            'OneDrive, Ollama in memory): quote the median with its range.</div>')
ui.footer("Evaluation numbers are in-distribution (labels rendered by LabelTwin itself); see the caveats.")
